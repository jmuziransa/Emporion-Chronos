"""The notebook kernel (Plan §53.3, §53.5) — research with the reach of
a data platform and the authority of a calculator.

The fences, enumerated: what a notebook touches is DuckDB over the
Parquet archive (budget-metered, costs visible) and nothing else. What
it never touches: the relay (no order shapes exist in the kernel's
interface — SQL is read-only by construction, single SELECT/WITH
statements only), the vault (no credential access), and write paths to
the record (outputs save WITH the notebook; the journal and the audit
chain are not writable from here). Per-session resource limits are
enforced by the runtime: a query budget, a wall-clock budget, and
DuckDB's own memory/threads caps."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from ..models.identity import utcnow
from ..models.library import Notebook, NotebookRun

QUERY_BUDGET = 20            # queries per run
SECONDS_BUDGET = 10.0        # wall-clock per run
MEMORY_LIMIT = "512MB"
THREADS = 2
MAX_ROWS_PER_CELL = 500      # outputs are for reading, not bulk export

WRITE_KEYWORDS = re.compile(
    r"\b(insert|update|delete|create|drop|alter|copy|attach|export|install|"
    r"load|pragma|call|attach)\b", re.IGNORECASE)
READ_ONLY_START = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)


def _readonly_violation(sql: str) -> str | None:
    stripped = sql.strip().rstrip(";")
    if ";" in stripped:
        return "one statement per cell — the kernel executes single queries only"
    if not READ_ONLY_START.match(stripped):
        return ("read-only: cells must begin with SELECT or WITH (§53.5: no "
                "order shapes exist in the kernel's interface)")
    match = WRITE_KEYWORDS.search(stripped)
    if match:
        return (f"read-only: {match.group(0).lower()} is a write keyword — "
                "the kernel cannot mutate anything")
    return None


def _views_for(archive: Any) -> dict[str, str]:
    """Pre-register one view per archived partition, so user SQL never
    sees a filesystem path: bars_<symbol>_<timeframe>."""
    root = Path(archive.root) if hasattr(archive, "root") else Path(str(archive))
    views: dict[str, str] = {}
    if not root.exists():
        return views
    for part in sorted(root.glob("*/*/data.parquet")):
        symbol, timeframe = part.parent.parent.name, part.parent.name
        safe = re.sub(r"[^a-z0-9_]", "_", f"bars_{symbol}_{timeframe}".lower())
        views[safe] = f"read_parquet('{part.as_posix()}')"
    return views


def run_notebook(db: Session, notebook: Notebook, archive: Any) -> NotebookRun:
    """Execute the cells: read-only SQL only, the budget metered per
    query, the costs visible in every cell's output, and the run told
    (and recorded) when a query exceeds the budget."""
    import duckdb

    started = time.perf_counter()
    outputs: list[dict[str, Any]] = []
    queries = 0
    over_budget = False

    con = duckdb.connect(":memory:")
    con.execute(f"SET memory_limit='{MEMORY_LIMIT}'")
    con.execute(f"SET threads={THREADS}")
    views = _views_for(archive)
    for name, source in views.items():
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM {source}")

    for index, cell in enumerate(notebook.cells or []):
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
            rows = result.fetchmany(MAX_ROWS_PER_CELL)
            columns = [d[0] for d in result.description]
            cell_seconds = time.perf_counter() - cell_started
            queries += 1
            out.update({"ok": True, "columns": columns,
                        "rows": [list(r) for r in rows],
                        "row_count": len(rows),
                        "cost": {"seconds": round(cell_seconds, 4),
                                 "query_number": queries},
                        "note": f"{queries}/{QUERY_BUDGET} queries, "
                                f"{round(time.perf_counter() - started, 2)}s "
                                "elapsed — the budget is part of the view"})
        except Exception as exc:          # DuckDB's own errors are data
            out.update({"ok": False, "error": f"duckdb: {exc}"})
        outputs.append(out)

    run = NotebookRun(notebook_id=notebook.id, outputs=outputs,
                      queries=queries,
                      seconds=round(time.perf_counter() - started, 4),
                      over_budget=over_budget)
    db.add(run)
    notebook.updated_at = utcnow()
    db.commit()
    con.close()
    return run
