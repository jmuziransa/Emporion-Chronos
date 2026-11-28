#!/usr/bin/env python3
"""Standalone migration runner for Emporion-Chronos.

Usage (from backend/):
    python -m db.migrate            # apply pending migrations to the configured DB
    python db/migrate.py            # same, direct invocation

Fresh databases receive the full schema (db/schema.sql) automatically when the
app first starts; this runner exists for existing deployments upgrading in
place and for CI.  Every migration is idempotent (IF NOT EXISTS) and tracked
in the schema_migrations table.
"""
from __future__ import annotations

import sys
from pathlib import Path

# allow `python db/migrate.py` from backend/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import Database  # noqa: E402


def main() -> int:
    db = Database()
    rows = db.query("SELECT name, applied_at FROM schema_migrations ORDER BY id")
    print("Applied migrations:")
    for r in rows:
        print(f"  {r['name']}  ({r['applied_at']})")
    db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
