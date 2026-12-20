"""The notebook kernel's isolation (§53.3, §53.5).

The kernel executes SQL that a *user* wrote, over a database file that also
holds nothing — but the DuckDB connection it runs on is a process-wide
capability. Before the lockdown, the keyword blocklist let this through:

    SELECT * FROM read_text('/proc/self/environ')

which returns the process environment: `EMPORION_VAULT_KEY`, `SECRET_KEY`,
every DSN. `read_parquet`, `read_csv`, `glob`, `httpfs` and `attach` were all
open too, so the "read-only research notebook" could read any file the core
could read and POST it anywhere. The fix is not a longer blocklist: the
connection disables external access and locks its configuration after the
trusted materialization phase, and a function allowlist runs before parsing.

These tests are the doorway: each one asserts a specific escape is closed.
"""

from __future__ import annotations

import pytest

from app.engines.notebooks import (ALLOWED_FUNCTIONS, FORBIDDEN_IDENTIFIERS,
                                   _readonly_violation, _strip_literals,
                                   run_notebook)
from app.models.library import Notebook


# -- the checker ---------------------------------------------------------------
#
# `_readonly_violation` is the pre-parse gate: it runs on literal-stripped SQL,
# so a string that merely *says* "DROP TABLE" is not a violation, and a comment
# cannot hide a statement.

@pytest.mark.parametrize("sql", [
    "SELECT * FROM read_text('/proc/self/environ')",
    "SELECT * FROM read_csv_auto('/etc/passwd')",
    "SELECT * FROM read_parquet('/data/secret.parquet')",
    "SELECT * FROM glob('/home/**')",
    "SELECT * FROM 'https://example.com/x.csv'",
    "ATTACH '/tmp/other.db' AS other",
    "SELECT * FROM sqlite_scan('/tmp/x.db', 'users')",
    "SELECT * FROM duckdb_settings()",
    "SELECT * FROM pg_read_file('/etc/shadow')",
])
def test_the_file_functions_are_named_forbidden(sql):
    assert _readonly_violation(sql) is not None


@pytest.mark.parametrize("sql", [
    "INSERT INTO t VALUES (1)",
    "UPDATE t SET x = 1",
    "DELETE FROM t",
    "DROP VIEW bars_eurusd_h1",
    "CREATE TABLE t(x INT)",
    "ALTER TABLE t ADD COLUMN y INT",
    "COPY t TO '/tmp/out.csv'",
    "PRAGMA database_list",
    "SELECT 1; SELECT 2",
    "WITH x AS (SELECT 1) DELETE FROM t",
])
def test_writes_and_multi_statement_sql_are_refused(sql):
    assert _readonly_violation(sql) is not None


@pytest.mark.parametrize("sql", [
    "SELECT COUNT(*) FROM bars_eurusd_h1",
    "SELECT * FROM bars_eurusd_h1 WHERE close > 1.08",
    "WITH x AS (SELECT close FROM bars_eurusd_h1) SELECT AVG(close) FROM x",
    "SELECT upper('drop table') AS harmless",       # literal, not a keyword
    "SELECT date_trunc('day', now())",
])
def test_ordinary_research_queries_pass(sql):
    assert _readonly_violation(sql) is None


def test_a_comment_cannot_hide_a_statement():
    assert _readonly_violation("SELECT 1 -- then\n; DELETE FROM t") is not None


def test_strip_literals_keeps_the_shape():
    stripped = _strip_literals("SELECT 'DROP TABLE x' AS s")
    assert "DROP" not in stripped
    assert "SELECT" in stripped and "FROM" not in stripped


def test_the_allowlist_is_a_small_explicit_set():
    """A permissive allowlist is the same bug with better manners."""
    assert "read_text" not in ALLOWED_FUNCTIONS
    assert "read_csv_auto" not in ALLOWED_FUNCTIONS
    assert {"sum", "avg", "count", "min", "max", "lag"} <= ALLOWED_FUNCTIONS
    assert FORBIDDEN_IDENTIFIERS.search("read_text") is not None


# -- the kernel, against a real archive ---------------------------------------

@pytest.fixture()
def archive():
    import tempfile
    from datetime import datetime, timedelta, timezone

    from app.data import ParquetArchive

    arch = ParquetArchive(tempfile.mkdtemp() + "/pq")
    for i in range(12):
        ts = datetime(2026, 10, 5, tzinfo=timezone.utc) + timedelta(hours=i)
        price = 1.0800 + 0.0001 * i
        arch.write_bars("EURUSD", "H1", [{
            "bar_ts": ts.isoformat(), "open": price, "high": price + 0.0005,
            "low": price - 0.0005, "close": price, "volume": 10.0,
            "tick_count": 2, "formation": "live", "revision": 0}])
    return arch


@pytest.fixture()
def notebook(db, user):
    row = Notebook(owner_id=user.id, title="isolation")
    db.add(row)
    db.commit()
    return row


def _run(db, notebook, archive, sql):
    notebook.cells = [{"kind": "sql", "body": sql}]
    db.commit()
    return run_notebook(db, notebook, archive)


def test_the_environment_is_not_reachable(db, notebook, archive):
    """The exact escape: `/proc/self/environ` through `read_text`."""
    run = _run(db, notebook, archive,
               "SELECT * FROM read_text('/proc/self/environ')")
    cell = run.outputs[0]
    assert cell["ok"] is False
    assert "read_text" in cell["error"] or "not permitted" in cell["error"]
    assert run.over_budget is True


def test_the_configuration_is_locked_after_materialization(db, notebook, archive):
    """Even a function the allowlist does not name cannot re-open the door,
    because the connection itself refuses file access once the load is done."""
    run = _run(db, notebook, archive, "SELECT COUNT(*) AS n FROM bars_eurusd_h1")
    assert run.outputs[0]["ok"] is True
    assert run.outputs[0]["rows"][0][0] == 12
    assert run.outputs[0]["isolation"]["external_access"] is False
    assert run.outputs[0]["isolation"]["configuration_locked"] is True
    assert run.outputs[0]["isolation"]["relations"] == ["bars_eurusd_h1"]


def test_a_write_that_gets_past_the_checker_cannot_touch_a_file(db, notebook, archive,
                                                                monkeypatch):
    """Defence in depth: pretend the checker missed something.

    The kernel's own database is a throwaway `:memory:` instance, so a `CREATE`
    inside it is ugly but harmless. What must not happen is a *file* or
    *network* write, and that is the engine-level fence: with external access
    off and the configuration locked, even a statement the pre-parse checker
    waved through cannot reach the filesystem.
    """
    from app.engines import notebooks as mod

    monkeypatch.setattr(mod, "_readonly_violation", lambda sql: None)
    run = _run(db, notebook, archive, "COPY (SELECT 1) TO '/tmp/kernel-escape.csv'")
    assert run.outputs[0]["ok"] is False
    assert "file system operations are disabled" in run.outputs[0]["error"].lower()

    # and the record is untouched: the cell ran against the in-memory copy
    run = _run(db, notebook, archive, "SELECT COUNT(*) FROM bars_eurusd_h1")
    assert run.outputs[0]["rows"][0][0] == 12


def test_a_failing_cell_does_not_lose_the_other_cells(db, user, archive):
    notebook = Notebook(owner_id=user.id, title="mixed", cells=[
        {"kind": "sql", "body": "SELECT COUNT(*) FROM bars_eurusd_h1"},
        {"kind": "sql", "body": "SELECT nope FROM bars_eurusd_h1"},
        {"kind": "sql", "body": "SELECT 1 AS one"},
    ])
    db.add(notebook)
    db.commit()
    run = run_notebook(db, notebook, archive)
    oks = [c["ok"] for c in run.outputs]
    assert oks == [True, False, True]
    assert run.outputs[1]["error"]
    assert run.outputs[0]["rows"][0][0] == 12


def test_a_markdown_cell_is_not_sql(db, user, archive):
    notebook = Notebook(owner_id=user.id, title="prose", cells=[
        {"kind": "markdown", "body": "# Notes\nDROP TABLE nothing"},
    ])
    db.add(notebook)
    db.commit()
    run = run_notebook(db, notebook, archive)
    assert run.queries == 0
    assert run.outputs[0]["ok"] is True


def test_row_caps_are_enforced(db, user, archive):
    """A cell cannot hand the browser a million rows (§53.3's memory worry)."""
    from app.engines.notebooks import MAX_ROWS_PER_CELL

    notebook = Notebook(owner_id=user.id, title="big", cells=[
        {"kind": "sql",
         "body": f"SELECT * FROM range({MAX_ROWS_PER_CELL * 2}) AS t(i)"},
    ])
    db.add(notebook)
    db.commit()
    run = run_notebook(db, notebook, archive)
    cell = run.outputs[0]
    assert cell["ok"] is True
    assert len(cell["rows"]) == MAX_ROWS_PER_CELL
    assert cell["truncated"] is True
