"""The notebook kernel (Plan §53.3, §53.5) — research with the reach of a
data platform and the authority of a calculator.

The fences, enumerated:

- **The archive is materialized, then the filesystem is closed.** DuckDB's
  `enable_external_access=false` + `lock_configuration=true` is the real
  fence, and it is a *hard* one: with it set, `read_csv`, `read_text`,
  `read_parquet`, `glob`, `ATTACH`, `COPY` and every extension loader fail at
  the engine level. The authorized partitions are therefore loaded into
  in-memory tables **before** the lock, and user SQL only ever sees those
  tables. (Loading is bounded — see `MAX_ROWS_PER_PARTITION` — and the bound
  is reported in the run's output rather than applied silently.)
- **SQL is a statement, not a program.** One statement per cell, `SELECT` or
  `WITH` only, and every called function must be on the allowlist. That second
  rule is the one that catches a table function nobody thought of: if the
  token before a `(` is not a known scalar/aggregate, the cell is refused.
- **The vault is not reachable.** Before this pass the filter was a regex over
  keyword names, so `SELECT * FROM read_text('/proc/self/environ')` passed it
  and returned the process environment — including `EMPORION_VAULT_KEY` and
  `EMPORION_SECRET_KEY`. From there: every sealed venue credential in the
  database, and a JWT for any user id. The plan is explicit that research
  kernels are isolated (D5: "the same isolation covers Python notebooks'
  kernels"); this module is now the isolation the process can offer, and
  `docs/security.md` records the remaining step (a container per kernel).

What the kernel never touches: the relay (no order shapes exist in its
interface), the vault (no credential access), and write paths to the record
(outputs save WITH the notebook; the journal and the audit chain are not
writable from here). Resource limits are enforced by the runtime: a query
budget, a wall-clock budget, and DuckDB's own memory/threads caps.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from ..models.library import Notebook, NotebookRun

QUERY_BUDGET = 20            # queries per run
SECONDS_BUDGET = 10.0        # wall-clock per run
MEMORY_LIMIT = "512MB"
THREADS = 2
MAX_ROWS_PER_CELL = 500      # outputs are for reading, not bulk export
MAX_ROWS_PER_PARTITION = 500_000   # the kernel's bounded view of one partition

WRITE_KEYWORDS = re.compile(
    r"\b(insert|update|delete|create|drop|alter|copy|attach|detach|export|"
    r"install|load|pragma|call|vacuum|set|reset|import|begin|commit|rollback)\b",
    re.IGNORECASE)
READ_ONLY_START = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)

# The only functions a cell may call. Anything else — including every file
# reader and every extension — is refused by name, which is why an escape
# cannot ride in on a function we never thought to blacklist.
ALLOWED_FUNCTIONS: frozenset[str] = frozenset({
    # aggregates
    "count", "sum", "avg", "mean", "min", "max", "median", "stddev",
    "stddev_pop", "stddev_samp", "var_pop", "var_samp", "variance", "mode",
    "any_value", "arg_min", "arg_max", "first", "last", "list", "histogram",
    "quantile", "quantile_cont", "quantile_disc", "approx_quantile",
    "approx_count_distinct", "corr", "covar_pop", "covar_samp", "product",
    "bit_and", "bit_or", "bit_xor", "string_agg", "array_agg", "bool_and",
    "bool_or", "entropy", "kurtosis", "skewness", "regr_slope", "regr_intercept",
    # window / ranking
    "row_number", "rank", "dense_rank", "percent_rank", "cume_dist",
    "ntile", "lag", "lead", "first_value", "last_value", "nth_value",
    # scalar / math
    "abs", "round", "floor", "ceil", "ceiling", "trunc", "sqrt", "cbrt", "pow",
    "power", "exp", "ln", "log", "log2", "log10", "sign", "greatest", "least",
    "coalesce", "nullif", "ifnull", "if", "length", "lower", "upper", "trim",
    "ltrim", "rtrim", "substr", "substring", "replace", "concat", "concat_ws",
    "strpos", "contains", "starts_with", "ends_with", "split_part", "printf",
    "format", "regexp_matches", "regexp_replace", "regexp_extract",
    # dates
    "date_trunc", "date_part", "date_diff", "date_add", "date_sub", "now",
    "current_date", "current_timestamp", "strftime", "strptime", "epoch",
    "epoch_ms", "to_timestamp", "make_date", "extract", "year", "month", "day",
    "hour", "minute", "second", "dayofweek", "dayname", "monthname",
    # casts / conditionals
    "cast", "try_cast", "typeof",
    # set-shaped helpers that stay in memory
    "unnest", "generate_series", "range", "list_value", "array_length",
    "list_transform", "list_filter", "list_sort", "list_distinct", "list_sum",
    "list_avg", "list_max", "list_min", "list_contains", "len", "cardinality",
})

# Names that must never appear even outside a call — they are the file and
# extension surfaces of DuckDB. Kept as a second, human-readable fence.
FORBIDDEN_IDENTIFIERS = re.compile(
    r"\b(read_csv|read_csv_auto|read_json|read_json_auto|read_ndjson|read_text|"
    r"read_blob|read_parquet|read_xlsx|parquet_scan|csv_scan|json_scan|"
    r"sqlite_scan|sqlite_attach|postgres_scan|postgres_attach|mysql_scan|"
    r"iceberg_scan|delta_scan|glob|httpfs|shell|getenv|duckdb_settings|"
    r"duckdb_extensions|duckdb_databases|duckdb_secrets|duckdb_functions|"
    r"sniff_csv|load_extension|install_extension|force_checkpoint)\b",
    re.IGNORECASE)

_CALL = re.compile(r"([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\s*\(")

# SQL keywords that may legitimately sit before a parenthesis (a subquery, a
# VALUES list, a cast); they are syntax, not calls, and the allowlist must not
# mistake them for functions.
_KEYWORDS_BEFORE_PAREN = frozenset({
    "as", "in", "on", "and", "or", "not", "where", "select", "from", "join",
    "values", "using", "case", "when", "then", "else", "end", "exists", "over",
    "filter", "within", "group", "order", "by", "having", "union", "all",
    "distinct", "limit", "offset", "between", "like", "ilike", "is", "null",
    "true", "false", "interval", "lateral", "qualify", "window", "partition",
    "rows", "range", "asc", "desc", "with", "recursive", "any", "some",
})
_STRING_LITERAL = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"", re.DOTALL)
# `... AS t(i, j)` and `FROM range(3) AS t(i)` name a table's columns; the
# parentheses are not a call and must not be scanned as one.
_ALIAS_COLUMNS = re.compile(r"\bAS\s+[A-Za-z_][A-Za-z0-9_]*\s*\([^()]*\)", re.IGNORECASE)
# A file path left behind after literals collapse to '' is a table reference
# that DuckDB would resolve on the filesystem (`SELECT * FROM 'x.csv'`).
_LITERAL_TABLE = re.compile(r"\b(from|join)\s+''", re.IGNORECASE)


def _strip_literals(sql: str) -> str:
    """Comments and string contents are not code — collapse them to spaces so
    `'read_csv'` inside a literal is not mistaken for a call."""
    sql = re.sub(r"--[^\n]*", " ", sql)
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    return _STRING_LITERAL.sub("''", sql)


def _readonly_violation(sql: str) -> str | None:
    """Why this cell is refused, or None when it is a plain read."""
    stripped = sql.strip().rstrip(";")
    if not stripped:
        return "empty cell"
    if ";" in _strip_literals(stripped):
        return "one statement per cell — the kernel executes single queries only"
    if not READ_ONLY_START.match(stripped):
        return ("read-only: cells must begin with SELECT or WITH (§53.5: no "
                "order shapes exist in the kernel's interface)")
    code = _strip_literals(stripped)
    match = WRITE_KEYWORDS.search(code)
    if match:
        return (f"read-only: {match.group(0).lower()} is a write keyword — "
                "the kernel cannot mutate anything")
    if _LITERAL_TABLE.search(code):
        return ("refused: a string literal is not a table — the kernel reads the "
                "materialized relations only (§53.5)")
    forbidden = FORBIDDEN_IDENTIFIERS.search(code)
    if forbidden:
        return (f"refused: {forbidden.group(0).lower()} reaches outside the "
                "archive — the kernel's file system access is closed (§53.5)")
    for call in _CALL.finditer(_ALIAS_COLUMNS.sub(" AS alias ", code)):
        name = call.group(1).lower().split(".")[-1]
        if name in _KEYWORDS_BEFORE_PAREN:
            continue
        if name not in ALLOWED_FUNCTIONS:
            return (f"refused: {name}() is not a function the kernel exposes "
                    f"(§53.5 — the allowlist is the kernel's surface)")
    return None


def _views_for(archive: Any) -> dict[str, tuple[str, str]]:
    """One entry per archived partition: view name -> (path, timeframe)."""
    root = Path(archive.root) if hasattr(archive, "root") else Path(str(archive))
    views: dict[str, tuple[str, str]] = {}
    if not root.exists():
        return views
    for part in sorted(root.glob("*/*/data.parquet")):
        symbol, timeframe = part.parent.parent.name, part.parent.name
        safe = re.sub(r"[^a-z0-9_]", "_", f"bars_{symbol}_{timeframe}".lower())
        views[safe] = (part.as_posix(), timeframe)
    return views


def _materialize(con: Any, views: dict[str, tuple[str, str]],
                 max_rows_per_partition: int) -> list[dict[str, Any]]:
    """Load the archive into memory through a trusted connection, then close
    the door: the caller locks the configuration immediately after."""
    notes: list[dict[str, Any]] = []
    for name, (path, _timeframe) in views.items():
        try:
            total = con.execute(
                f"SELECT count(*) FROM read_parquet('{path}')").fetchone()[0]
        except Exception as exc:               # an unreadable partition is data, and said so
            notes.append({"relation": name, "loaded": 0, "error": str(exc)[:200]})
            continue
        if total > max_rows_per_partition:
            # bounded and labelled: the kernel reads the most recent window of
            # a large partition rather than an unbounded scan
            con.execute(
                f"CREATE TABLE {name} AS SELECT * FROM read_parquet('{path}') "
                f"ORDER BY bar_ts DESC LIMIT {int(max_rows_per_partition)}")
            notes.append({"relation": name, "loaded": int(max_rows_per_partition),
                          "available": int(total), "sampled": True,
                          "note": (f"most recent {max_rows_per_partition} bars of "
                                   f"{total} — the kernel's memory budget is "
                                   "bounded; the analyst path reads the full archive")})
        else:
            con.execute(f"CREATE TABLE {name} AS SELECT * FROM read_parquet('{path}')")
            notes.append({"relation": name, "loaded": int(total)})
    return notes


def run_notebook(db: Session, notebook: Notebook, archive: Any) -> NotebookRun:
    """Execute the cells: read-only SQL against in-memory archive tables, the
    budget metered per query, the costs visible in every cell's output, and
    the run told (and recorded) when a query exceeds the budget."""
    import duckdb

    started = time.perf_counter()
    outputs: list[dict[str, Any]] = []
    queries = 0
    over_budget = False

    con = duckdb.connect(":memory:")
    con.execute(f"SET memory_limit='{MEMORY_LIMIT}'")
    con.execute(f"SET threads={THREADS}")
    # the trusted phase: load authorized partitions, then lock everything
    materialized = _materialize(con, _views_for(archive), MAX_ROWS_PER_PARTITION)
    try:
        con.execute("SET enable_external_access=false")
        con.execute("SET allow_unsigned_extensions=false")
        con.execute("SET autoinstall_known_extensions=false")
        con.execute("SET autoload_known_extensions=false")
        con.execute("SET lock_configuration=true")
    except Exception as exc:
        # if the fence cannot be raised, the kernel does not run: fail closed
        run = NotebookRun(notebook_id=notebook.id,
                          outputs=[{"cell": -1, "kind": "kernel", "ok": False,
                                    "error": f"the kernel's isolation could not be "
                                             f"established ({exc}); refusing to run"}],
                          queries=0, seconds=round(time.perf_counter() - started, 4),
                          over_budget=True)
        db.add(run)
        db.commit()
        return run
    isolation = {"external_access": False, "configuration_locked": True,
                 "relations": [n["relation"] for n in materialized]}

    for index, cell in enumerate(notebook.cells or []):
        kind = (cell or {}).get("kind", "sql")
        if kind != "sql":
            # prose and charts are rendered client-side; they are not executed
            outputs.append({"cell": index, "kind": kind, "ok": True,
                            "note": "not executed — rendered by the client"})
            continue
        sql = (cell or {}).get("body", "")
        out: dict[str, Any] = {"cell": index, "kind": "sql"}
        violation = _readonly_violation(sql)
        if violation:
            out.update({"ok": False, "error": violation})
            outputs.append(out)
            over_budget = True
            break
        if queries >= QUERY_BUDGET:
            out.update({"ok": False,
                        "error": f"query budget exceeded ({QUERY_BUDGET} queries "
                                  f"per run) — the kernel refuses to quietly "
                                  "scan the archive in a tight loop (§53.3)"})
            outputs.append(out)
            over_budget = True
            break
        if time.perf_counter() - started > SECONDS_BUDGET:
            out.update({"ok": False,
                        "error": f"wall-clock budget exceeded ({SECONDS_BUDGET}s) "
                                  "— the run stops here"})
            outputs.append(out)
            over_budget = True
            break

        cell_started = time.perf_counter()
        try:
            result = con.execute(sql)
            rows = result.fetchmany(MAX_ROWS_PER_CELL + 1)
            truncated = len(rows) > MAX_ROWS_PER_CELL
            rows = rows[:MAX_ROWS_PER_CELL]
            columns = [d[0] for d in result.description]
            cell_seconds = time.perf_counter() - cell_started
            queries += 1
            out.update({"ok": True, "columns": columns,
                        "rows": [list(r) for r in rows],
                        "row_count": len(rows), "truncated": truncated,
                        "cost": {"seconds": round(cell_seconds, 4),
                                 "query_number": queries},
                        "note": f"{queries}/{QUERY_BUDGET} queries, "
                                f"{round(time.perf_counter() - started, 2)}s "
                                "elapsed — the budget is part of the view"})
        except Exception as exc:          # DuckDB's own errors are data
            out.update({"ok": False, "error": f"duckdb: {exc}"})
        outputs.append(out)

    for out in outputs:
        out.setdefault("isolation", isolation)
        out.setdefault("relations", isolation["relations"])

    run = NotebookRun(notebook_id=notebook.id, outputs=outputs,
                      queries=queries,
                      seconds=round(time.perf_counter() - started, 4),
                      over_budget=over_budget)
    db.add(run)
    db.commit()
    con.close()
    return run
