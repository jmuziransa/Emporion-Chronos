"""The federation (Plan §50.8) — DuckDB over the Parquet archive: the
research read path. Returns, correlation, seasonality, volume profile —
computed where the data lives, over the same immutable partitions the
manifests checksum. Research never touches the hot store: the hot store
is for now, the archive is for knowledge."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb


class Federation:
    def __init__(self, archive: Any) -> None:
        self.archive = archive

    def _path(self, instrument: str, timeframe: str) -> Path:
        return self.archive.root / instrument / timeframe / "data.parquet"

    def _require(self, instrument: str, timeframe: str) -> Path:
        path = self._path(instrument, timeframe)
        if not path.exists():
            raise FileNotFoundError(
                f"no archived bars for {instrument} {timeframe} — the deploy form "
                "reports coverage honestly (§28.2); query what exists")
        return path

    # -- returns ------------------------------------------------------------

    def daily_returns(self, instrument: str, timeframe: str) -> list[float]:
        """Close-to-close simple returns, in bar order. The first bar has
        no prior close and returns nothing."""
        path = self._require(instrument, timeframe)
        rows = duckdb.sql(f"""
            WITH ordered AS (
                SELECT bar_ts, close,
                       LAG(close) OVER (ORDER BY bar_ts) AS prev_close
                FROM read_parquet('{path}')
            )
            SELECT (close - prev_close) / prev_close AS ret
            FROM ordered WHERE prev_close IS NOT NULL
        """).fetchall()
        return [float(r[0]) for r in rows]

    # -- correlation ----------------------------------------------------------

    def correlation(self, symbols: list[str], timeframe: str) -> list[list[float]]:
        """Pearson correlation of returns, aligned on bar_ts. Self-
        correlation is exactly 1; missing bars on either side drop out of
        the alignment (coverage honesty — never padded with zeros)."""
        series: dict[str, dict[str, float]] = {}
        for symbol in symbols:
            path = self._require(symbol, timeframe)
            rows = duckdb.sql(f"""
                WITH ordered AS (
                    SELECT bar_ts, close,
                           LAG(close) OVER (ORDER BY bar_ts) AS prev_close
                    FROM read_parquet('{path}')
                )
                SELECT bar_ts, (close - prev_close) / prev_close AS ret
                FROM ordered WHERE prev_close IS NOT NULL
            """).fetchall()
            series[symbol] = {str(ts): float(ret) for ts, ret in rows}

        n = len(symbols)
        out = [[0.0] * n for _ in range(n)]
        for i, a in enumerate(symbols):
            for j, b in enumerate(symbols):
                if i == j:
                    out[i][j] = 1.0
                    continue
                common = sorted(set(series[a]) & set(series[b]))
                if not common:
                    continue
                xa = [series[a][k] for k in common]
                xb = [series[b][k] for k in common]
                out[i][j] = _pearson(xa, xb)
        return out

    # -- seasonality ------------------------------------------------------------

    def seasonality(self, instrument: str, timeframe: str) -> dict[str, Any]:
        """Mean return by hour-of-day over the archive — the 'what time of
        day does this instrument actually move' question, answered from
        recorded bars (§55.4: statistics on the record, labeled by it)."""
        path = self._require(instrument, timeframe)
        rows = duckdb.sql(f"""
            WITH ordered AS (
                SELECT bar_ts, close,
                       LAG(close) OVER (ORDER BY bar_ts) AS prev_close
                FROM read_parquet('{path}')
            )
            SELECT date_part('hour', CAST(bar_ts AS TIMESTAMPTZ)) AS h,
                   COUNT(*) AS n,
                   AVG((close - prev_close) / prev_close) AS mean_ret
            FROM ordered WHERE prev_close IS NOT NULL
            GROUP BY h ORDER BY h
        """).fetchall()
        by_hour = {int(h): {"n": int(n), "mean_return": float(m)} for h, n, m in rows}
        return {"sample_bars": sum(v["n"] for v in by_hour.values()),
                "by_hour": {str(h): v for h, v in sorted(by_hour.items())}}

    # -- volume profile ------------------------------------------------------------

    def volume_profile(self, instrument: str, timeframe: str,
                       bins: int = 24) -> list[dict[str, Any]]:
        """Where the price actually spent its time: an equal-width histogram
        of closes. Bins are returned full-width — an empty bin says 'never
        traded here' (§35.3's honesty rule: no synthesized ladders)."""
        path = self._require(instrument, timeframe)
        rows = duckdb.sql(f"""
            SELECT MIN(close), MAX(close), COUNT(*) FROM read_parquet('{path}')
        """).fetchall()
        if not rows or not rows[0][2]:
            return []
        lo, hi, total = float(rows[0][0]), float(rows[0][1]), int(rows[0][2])
        span = hi - lo
        counts = duckdb.sql(f"""
            WITH bounds AS (SELECT {lo} AS lo, {hi} AS hi, {span} AS span)
            SELECT CASE WHEN span = 0 OR close = hi THEN {bins - 1}
                        ELSE CAST(FLOOR((close - lo) * {bins} / span) AS INT) END AS bin_idx,
                   COUNT(*) AS n
            FROM read_parquet('{path}'), bounds
            GROUP BY 1
        """).fetchall()
        by_bin = {int(b): int(n) for b, n in counts}
        width = (span / bins) if span else 0.0
        return [{"bin": k, "price_low": lo + k * width,
                 "price_high": lo + (k + 1) * width,
                 "count": by_bin.get(k, 0),
                 "share": by_bin.get(k, 0) / total}
                for k in range(bins)]


def _pearson(xa: list[float], xb: list[float]) -> float:
    n = len(xa)
    if n < 2:
        return 0.0
    ma = sum(xa) / n
    mb = sum(xb) / n
    cov = sum((a - ma) * (b - mb) for a, b in zip(xa, xb))
    va = sum((a - ma) ** 2 for a in xa)
    vb = sum((b - mb) ** 2 for b in xb)
    if va <= 0.0 or vb <= 0.0:
        return 0.0
    return cov / (va ** 0.5 * vb ** 0.5)
