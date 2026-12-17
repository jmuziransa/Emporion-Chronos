"""The data plane (Plan §50) — one path from every venue's wire to the
ring, the bars, the archive, and research:

- grammar    : the normalized tick, v1 (§50.6)
- quality    : the gate every tick passes — outlier/stale/out-of-order
               rejections with reasons, quarantine-with-evidence, the
               §50.5 state machine (healthy/degraded/quarantined/halted)
- registry   : the instrument registry (§50.7) — one list, no private copies
- rollup     : ticks form bars; a closed bar closes only when the next
               window's tick arrives (§50.2)
- archive    : Parquet partitions with checksum manifests (§27.3)
- federation : DuckDB over the archive — the research read path (§50.8)
- pipeline   : the composition — gate, ring, three-store persistence (§42.5)

Redis is a cache, never the record (§24.1); Postgres is the record;
Parquet is the immutable archive. A recomputed bar is a revision, never
a silent overwrite."""

from .archive import ParquetArchive
from .federation import Federation
from .grammar import GRAMMAR_VERSION, Tick, make_tick
from .pipeline import IngestionPipeline
from .quality import QualityGate, QualityState, Verdict
from .registry import InstrumentRegistry
from .rollup import TIMEFRAMES, ClosedBar, bar_start_ms, rollup_tick

__all__ = [
    "ParquetArchive", "Federation", "GRAMMAR_VERSION", "Tick", "make_tick",
    "IngestionPipeline", "QualityGate", "QualityState", "Verdict",
    "InstrumentRegistry", "TIMEFRAMES", "ClosedBar", "bar_start_ms", "rollup_tick",
]
