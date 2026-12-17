"""The Parquet archive (Plan §27.3) — the immutable cold layer. Closed bars
land partitioned by instrument and timeframe; every partition carries a
checksum manifest (rows, sha256 of content, updated_at) so a corrupt or
half-written partition is DETECTABLE, not silently trusted."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

SCHEMA = pa.schema([
    ("bar_ts", pa.string()), ("open", pa.float64()), ("high", pa.float64()),
    ("low", pa.float64()), ("close", pa.float64()), ("volume", pa.float64()),
    ("tick_count", pa.int64()), ("formation", pa.string()), ("revision", pa.int64()),
])


class ParquetArchive:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)

    def _partition(self, instrument: str, timeframe: str) -> Path:
        part = self.root / instrument / timeframe
        part.mkdir(parents=True, exist_ok=True)
        return part

    # -- writes (upsert by bar_ts: a recompute is a revision, §50.2) ---------

    def write_bars(self, instrument: str, timeframe: str,
                   bars: list[dict[str, Any]]) -> int:
        """Upsert bars into the partition, then rewrite the manifest with
        the new content checksum. Returns the partition's row count."""
        part = self._partition(instrument, timeframe)
        rows = {b["bar_ts"]: dict(b) for b in self.read_bars(instrument, timeframe)}
        for b in bars:
            rows[b["bar_ts"]] = dict(b)
        ordered = [rows[k] for k in sorted(rows)]

        table = pa.Table.from_pylist(ordered, schema=SCHEMA)
        data_path = part / "data.parquet"
        pq.write_table(table, data_path)

        content = data_path.read_bytes()
        manifest = {
            "instrument": instrument, "timeframe": timeframe,
            "rows": len(ordered),
            "content_sha256": hashlib.sha256(content).hexdigest(),
            "columns": SCHEMA.names,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        (part / "manifest.json").write_text(json.dumps(manifest, indent=2))
        return len(ordered)

    # -- reads ---------------------------------------------------------------

    def read_bars(self, instrument: str, timeframe: str) -> list[dict[str, Any]]:
        data_path = self.root / instrument / timeframe / "data.parquet"
        if not data_path.exists():
            return []
        table = pq.read_table(data_path, schema=SCHEMA)
        return table.to_pylist()

    def verify_manifest(self, instrument: str, timeframe: str) -> bool:
        """§27.3: the manifest's checksum must match the bytes on disk."""
        part = self.root / instrument / timeframe
        manifest_path = part / "manifest.json"
        if not manifest_path.exists():
            return False
        data_path = part / "data.parquet"
        if not data_path.exists():
            return False
        manifest = json.loads(manifest_path.read_text())
        digest = hashlib.sha256(data_path.read_bytes()).hexdigest()
        return digest == manifest["content_sha256"]

    def coverage(self, instrument: str) -> dict[str, dict[str, Any]]:
        """§28.2: what history exists per timeframe — the deploy form's
        honesty about coverage."""
        out: dict[str, dict[str, Any]] = {}
        if not (self.root / instrument).exists():
            return out
        for part in sorted((self.root / instrument).iterdir()):
            if not part.is_dir():
                continue
            bars = self.read_bars(instrument, part.name)
            if not bars:
                continue
            out[part.name] = {
                "count": len(bars),
                "first": bars[0]["bar_ts"],
                "last": bars[-1]["bar_ts"],
                "manifest_ok": self.verify_manifest(instrument, part.name),
            }
        return out
