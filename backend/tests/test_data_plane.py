"""Phase 0.5 tests — the data plane (§50) and the Phase 0.5 gate: a closed
bar reaches Redis, Postgres, and Parquet within one rollup tick (§42.5)."""

import time
from datetime import datetime, timezone

import pytest

from app.data import (Federation, IngestionPipeline, ParquetArchive,
                      QualityGate, QualityState, bar_start_ms)
from app.data.grammar import GRAMMAR_VERSION, make_tick
from app.models.market import Bar, BarCatalog, Instrument, QuarantinedTick

from conftest import LEADER_TRADE  # noqa: F401


@pytest.fixture()
def venue(db):
    from app.models.trading import Venue

    v = Venue(slug="paper", name="Paper", kind="paper", auth_model="none", paper_default=True)
    db.add(v)
    db.commit()
    return v


@pytest.fixture()
def eurusd(db, venue):
    from app.data.registry import InstrumentRegistry

    row, err = InstrumentRegistry(db).propose(
        venue.id, "EURUSD", symbol="EURUSD", kind="forex",
        units_per_lot=100_000.0, lot_step=0.01)
    assert err is None
    db.commit()
    return row


@pytest.fixture()
def pipeline(db, hot, tmp_path, eurusd):
    pipe = IngestionPipeline(db, hot, archive_root=tmp_path / "parquet")
    pipe.register_instrument(eurusd)
    return pipe


def tick_price(pipe, ts_ms, price, volume=1.0):
    return pipe.ingest_raw("EURUSD", ts_ms, bid=price - 0.00005, ask=price + 0.00005,
                           volume=volume, connection_id="paper-1")


def test_tick_grammar_shape():
    """§50.6: the normalized tick — versioned, two-sided or last-trade,
    venue offset recorded, nothing derived stored."""
    t = make_tick("EURUSD", 1_700_000_000_000, bid=1.0843, ask=1.0844, volume=2.0)
    assert t.grammar == GRAMMAR_VERSION
    assert t.mid == pytest.approx(1.08435)
    assert t.to_dict()["instrument"] == "EURUSD"

    last_only = make_tick("AAPL", 1_700_000_000_000, last=187.5)
    assert last_only.bid is None and last_only.mid == 187.5

    with pytest.raises(ValueError):
        make_tick("EURUSD", 0)  # at least one of bid/ask/last
    with pytest.raises(ValueError):
        make_tick("EURUSD", 0, bid=1.08)  # two-sided venues carry both sides


def test_quality_gate_rejects_outlier_price():
    """§27.1: reject beyond 5 percent price deviation from the last good tick."""
    gate = QualityGate()
    assert gate.check(make_tick("X", 1000, bid=100.0, ask=100.02)).ok
    verdict = gate.check(make_tick("X", 1100, bid=101.0, ask=101.02))
    assert verdict.ok
    bad = gate.check(make_tick("X", 1200, bid=120.0, ask=120.02))  # ~19% jump
    assert not bad.ok and bad.reason == "outlier-price"


def test_quality_gate_rejects_outlier_size():
    """§27.1: reject beyond 10x the 60-second median size."""
    gate = QualityGate()
    for i in range(10):
        gate.check(make_tick("X", 1000 + i, bid=100.0, ask=100.02, volume=5.0))
    verdict = gate.check(make_tick("X", 1100, bid=100.0, ask=100.02, volume=500.0))
    assert not verdict.ok and verdict.reason == "outlier-size"


def test_quality_gate_rejects_out_of_order():
    gate = QualityGate()
    assert gate.check(make_tick("X", 2000, bid=100.0, ask=100.02)).ok
    verdict = gate.check(make_tick("X", 1000, bid=100.0, ask=100.02))
    assert not verdict.ok and verdict.reason == "out-of-order"


def test_quality_state_machine_quarantines_and_recovers():
    """§27.1/§50.5: a symbol whose reject rate exceeds 1 percent is
    quarantined; recovery needs evidence (N clean ticks)."""
    gate = QualityGate()
    ts = 1_000
    # 60% rejects over 100 ticks -> quarantine
    for i in range(100):
        t = make_tick("X", ts, bid=100.0 if i % 5 == 0 else 130.0, ask=100.02)
        ts += 1_000
        gate.check(t)
    assert gate.state_of("X") == QualityState.QUARANTINED
    assert "reject rate" in (gate.reason_of("X") or "")

    # recovery evidence: 100 clean ticks
    for i in range(100):
        gate.check(make_tick("X", ts, bid=100.0, ask=100.02))
        ts += 1_000
    assert gate.state_of("X") == QualityState.HEALTHY

    # staleness degrades; halt is explicit
    assert gate.mark_stale("Y")
    assert gate.state_of("Y") == QualityState.DEGRADED
    assert gate.mark_halted("Y")
    assert gate.state_of("Y") == QualityState.HALTED
    assert gate.recover_from_halt("Y")
    assert gate.state_of("Y") == QualityState.HEALTHY


def test_pipeline_closed_bar_reaches_all_three_stores(pipeline, db, hot, eurusd):
    """THE PHASE 0.5 GATE (§42.5): a closed bar reaches Postgres, Redis, and
    Parquet within one rollup tick."""
    t0 = 1_700_000_000_000  # aligned to a minute
    base = bar_start_ms(t0, 60_000)

    tick_price(pipeline, base + 1_000, 1.0840)
    tick_price(pipeline, base + 20_000, 1.0850)
    tick_price(pipeline, base + 50_000, 1.0845)
    # a tick in the NEXT minute closes the previous M1 bar
    tick_price(pipeline, base + 61_000, 1.0860)

    # 1) Postgres — the record
    bars = db.query(Bar).all()
    assert len(bars) == 1
    closed = bars[0]
    assert closed.timeframe == "M1"
    assert closed.open == pytest.approx(1.08400, abs=1e-5)
    assert closed.high == pytest.approx(1.08500, abs=1e-5)
    assert closed.low == pytest.approx(1.08400, abs=1e-5)
    assert closed.close == pytest.approx(1.08450, abs=1e-5)

    # 2) Redis — the bar cache + the tick ring
    cached = hot.last_bars("EURUSD", "M1")
    assert len(cached) == 1 and cached[0]["close"] == pytest.approx(1.0845, abs=1e-5)
    assert len(hot.last_ticks("EURUSD", 10)) == 4

    # 3) Parquet — the archive
    archived = pipeline.archive.read_bars("EURUSD", "M1")
    assert len(archived) == 1
    assert archived[0]["close"] == pytest.approx(1.0845, abs=1e-5)

    # the catalog records the covered range with parquet_ok
    cat = db.query(BarCatalog).filter(BarCatalog.timeframe == "M1").one()
    assert cat.parquet_ok is True and cat.bar_count == 1


def test_pipeline_quarantines_bad_ticks_not_drops(pipeline, db):
    t0 = bar_start_ms(1_700_000_000_000, 60_000)
    tick_price(pipeline, t0 + 1_000, 1.0840)
    verdict = tick_price(pipeline, t0 + 2_000, 1.5)   # ~38% away
    assert not verdict.ok
    quarantined = db.query(QuarantinedTick).all()
    assert len(quarantined) == 1
    assert quarantined[0].reason == "outlier-price"
    assert quarantined[0].tick["instrument"] == "EURUSD"   # evidence kept


def test_rollup_revision_not_silent_overwrite(pipeline, db, eurusd):
    """§50.2: a recomputed bar becomes a revision, never a silent overwrite."""
    from app.data.rollup import ClosedBar

    t0 = bar_start_ms(1_700_000_000_000, 60_000)
    tick_price(pipeline, t0 + 1_000, 1.0840)
    tick_price(pipeline, t0 + 61_000, 1.0850)  # closes the bar

    # recompute the same bar with different values (a corrected tick arrived)
    bar_ts = datetime.fromtimestamp(t0 / 1000.0, tz=timezone.utc)
    recompute = ClosedBar(instrument="EURUSD", timeframe="M1", bar_ts=bar_ts,
                          open=1.0840, high=1.0860, low=1.0840, close=1.0860,
                          volume=99.0, tick_count=2)
    pipeline.persist_closed([recompute])
    bars = db.query(Bar).all()
    assert len(bars) == 1                     # not duplicated
    assert bars[0].revision == 1              # the recomputation is recorded


def test_multi_timeframe_rollup(pipeline, db):
    t0 = bar_start_ms(1_700_000_000_000, 3_600_000)  # hour-aligned
    for minute in range(3):
        for sec in (1_000, 30_000, 59_000):
            tick_price(pipeline, t0 + minute * 60_000 + sec, 1.0800 + minute * 0.001)
    # close the hour
    tick_price(pipeline, t0 + 3_600_000 + 1_000, 1.0850)

    m1 = db.query(Bar).filter(Bar.timeframe == "M1").count()
    h1 = db.query(Bar).filter(Bar.timeframe == "H1").count()
    m5 = db.query(Bar).filter(Bar.timeframe == "M5").count()
    assert m1 == 3 and h1 == 1
    assert m5 >= 1  # M5 bars formed from the same ticks


def test_archive_manifest_and_coverage(pipeline, tmp_path):
    t0 = bar_start_ms(1_700_000_000_000, 60_000)
    tick_price(pipeline, t0 + 1_000, 1.0840)
    tick_price(pipeline, t0 + 61_000, 1.0850)

    # §27.3: the partition's checksum manifest exists and verifies
    manifests = list((tmp_path / "parquet").rglob("manifest.json"))
    assert len(manifests) == 1
    import json

    data = json.loads(manifests[0].read_text())
    assert data["rows"] == 1 and len(data["content_sha256"]) == 64

    coverage = pipeline.archive.coverage("EURUSD")
    assert coverage["M1"]["count"] == 1


def test_federation_queries_the_archive(pipeline, db, hot, tmp_path, eurusd):
    """§50.8: DuckDB federation over Parquet — the research read path."""
    import random

    rng = random.Random(11)
    t0 = bar_start_ms(1_700_000_000_000, 3_600_000)
    price = 1.0800
    for hour in range(30):
        for minute in range(60):
            price += rng.gauss(0, 0.0004)
            tick_price(pipeline, t0 + hour * 3_600_000 + minute * 60_000 + 1_000, price)
        tick_price(pipeline, t0 + (hour + 1) * 3_600_000 + 1_000, price)  # close the hour

    fed = Federation(pipeline.archive)
    returns = fed.daily_returns("EURUSD", "H1")
    assert len(returns) == 29  # first bar has no prior close
    corr = fed.correlation(["EURUSD", "EURUSD"], "H1")
    assert corr[0][1] == pytest.approx(1.0)  # self-correlation is exactly 1

    season = fed.seasonality("EURUSD", "H1")
    assert season["sample_bars"] == 29

    profile = fed.volume_profile("EURUSD", "H1", bins=12)
    assert len(profile) == 12
    assert pytest.approx(sum(p["share"] for p in profile), abs=1e-6) == 1.0


def test_instrument_registry_validates_shape_and_dedups(db, venue):
    """§50.7: a symbol without a lot step is rejected with the reason; a
    lot-step change is a data-quality event; delisting never deletes."""
    from app.data.registry import InstrumentRegistry

    reg = InstrumentRegistry(db)
    row, err = reg.propose(venue.id, "GBPUSD")  # no lot_step
    assert row is None and "lot step" in err

    row, err = reg.propose(venue.id, "GBPUSD", symbol="GBPUSD", lot_step=0.01)
    assert err is None and row.symbol == "GBPUSD"

    # same proposal: idempotent no-op
    again, err = reg.propose(venue.id, "GBPUSD", lot_step=0.01)
    assert again.id == row.id and err is None

    # metadata change: recorded as a quality event (§50.7)
    _, err = reg.propose(venue.id, "GBPUSD", lot_step=0.001)
    assert err and "lot_step" in err

    assert reg.delist(row.id)
    assert reg.by_symbol("GBPUSD") == []          # delisted, never deleted
    assert db.get(Instrument, row.id) is not None
