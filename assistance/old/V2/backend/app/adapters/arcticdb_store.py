"""ArcticDB store — optional versioned time-series backend (Man Group).

``arcticdb`` (Apache-2.0, pip wheel on linux x86_64) stores versioned
DataFrames on LMDB (local) or S3:

    Arctic("lmdb:///path") -> get_library("candles") -> lib.write/read/append

This module wraps the pieces the data engine would need.  Without arcticdb
every call returns a structured not-installed result — the default SQLite
candle store always works.
"""
from __future__ import annotations

from typing import Any

INSTALL_HINT = "pip install arcticdb"


def available() -> bool:
    try:
        import arcticdb  # noqa: F401, PLC0415
        return True
    except ImportError:
        return False


def _not_installed() -> dict[str, Any]:
    return {"ok": False, "installed": False, "error": "arcticdb not installed",
            "install": INSTALL_HINT,
            "note": "the default SQLite candle store is active"}


def connect(uri: str = "lmdb:///tmp/emporion-arctic"):
    """Return an Arctic handle or None (not installed)."""
    if not available():
        return None
    from arcticdb import Arctic  # noqa: PLC0415 — deliberate lazy import
    return Arctic(uri)


def write(library: str, symbol: str, df) -> dict[str, Any]:
    """Versioned write of a candles DataFrame."""
    if not available():
        return _not_installed()
    try:
        arc = connect()
        lib = arc.get_library(library, create_if_missing=True)
        lib.write(symbol, df)
        return {"ok": True, "library": library, "symbol": symbol,
                "rows": int(len(df))}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "installed": True, "error": str(exc)}


def read(library: str, symbol: str) -> dict[str, Any]:
    """Read the latest version; returns the frame under ``data``."""
    if not available():
        return _not_installed()
    try:
        arc = connect()
        lib = arc.get_library(library)
        item = lib.read(symbol)
        return {"ok": True, "library": library, "symbol": symbol,
                "data": item.data}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "installed": True, "error": str(exc)}
