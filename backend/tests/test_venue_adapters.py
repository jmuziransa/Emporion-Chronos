"""D31's fixture suites: the Match-Trader and TradeLocker codecs and
adapters, tested against §45.6's recorded request/response pairs — no
live account needed, and the codec is pure, so this is the exhaustively
testable pyramid bottom (§64.2)."""

import pytest

from app.venues.base import FixtureTransport
from app.venues.matchtrader import MatchTraderAdapter, MatchTraderCodec
from app.venues.tradelocker import TradeLockerAdapter, TradeLockerCodec


# -- Match-Trader ---------------------------------------------------------------

MT_FILL = {"status": "FILLED", "ticket": 88121, "symbol": "EURUSD",
           "side": "BUY", "volume": 0.5, "filledVolume": 0.5, "fillPrice": 1.08442}
MT_REJECT = {"status": "REJECTED", "message": "not enough free margin",
             "reasonCode": "NOT_ENOUGH_MONEY"}
MT_WORKING = {"status": "PLACED", "ticket": 88122}
MT_CANCEL_OK = {"status": "OK"}
MT_POSITIONS = {"positions": [
    {"symbol": "EURUSD", "side": "buy", "volume": 0.5, "avgPrice": 1.0840},
    {"symbol": "XAUUSD", "side": "sell", "volume": 2.0, "avgPrice": 2610.5},
]}


def test_matchtrader_place_encodes_and_fills():
    transport = FixtureTransport([MT_FILL])
    adapter = MatchTraderAdapter(transport)
    adapter.connect({})

    response = adapter.place_order({
        "instrument": "EURUSD", "side": "buy", "type": "market",
        "quantity": 0.5, "client_order_id": "ec-1",
    })
    assert response["ok"] and response["status"] == "filled"
    assert response["venue_order_id"] == "88121"
    assert response["fill"]["price"] == 1.08442
    assert response["fill"]["truth_label"] == "declared"

    # the wire format the venue expects (§45.11: transport = the only
    # module that knows the format; the codec's encode is what it sends)
    sent = transport.sent[0]
    assert sent["payload"] == {
        "symbol": "EURUSD", "side": "BUY", "volume": 0.5,
        "orderType": "MARKET", "price": None, "clientTag": "ec-1",
    }


def test_matchtrader_rejection_maps_to_the_taxonomy():
    transport = FixtureTransport([MT_REJECT])
    adapter = MatchTraderAdapter(transport)
    response = adapter.place_order({
        "instrument": "EURUSD", "side": "buy", "type": "market", "quantity": 5.0})
    assert not response["ok"]
    assert response["normalized"] == "insufficient-margin"
    assert response["error"] == "not enough free margin"


def test_matchtrader_unmapped_code_surfaces_verbatim():
    codec = MatchTraderCodec()
    assert codec.map_error("SOMETHING_NEW") == "unknown-SOMETHING_NEW"


def test_matchtrader_positions_normalize():
    transport = FixtureTransport([MT_POSITIONS])
    adapter = MatchTraderAdapter(transport)
    positions = adapter.venue_truth()
    assert positions["truth_label"] == "declared"
    assert positions["positions"] == [
        {"instrument": "EURUSD", "qty": 0.5, "avg_price": 1.0840},
        {"instrument": "XAUUSD", "qty": -2.0, "avg_price": 2610.5},
    ]


def test_matchtrader_capability_declared():
    decl = MatchTraderAdapter.capability.to_dict()
    assert decl["venue"] == "matchtrader"
    assert decl["hedging"] is False          # the venue nets (§46.5)
    assert decl["trailing_stops"] == "native"


def test_matchtrader_cancel():
    transport = FixtureTransport([MT_CANCEL_OK])
    adapter = MatchTraderAdapter(transport)
    assert adapter.cancel_order("88122")["ok"] is True


# -- TradeLocker ------------------------------------------------------------------

TL_FILL = {"success": True, "orderId": 5150, "instrument": "EURUSD",
           "side": "buy", "filledQuantity": 0.3, "averagePrice": 1.08450}
TL_REJECT = {"success": False, "message": "insufficient funds",
             "errorCode": "INSUFFICIENT_FUNDS"}
TL_CANCEL_OK = {"success": True}
TL_POSITIONS = {"positions": [
    {"instrument": "EURUSD", "side": "buy", "quantity": 0.3, "averagePrice": 1.0840},
]}


def test_tradelocker_place_encodes_and_fills():
    transport = FixtureTransport([TL_FILL])
    adapter = TradeLockerAdapter(transport)
    adapter.connect({})

    response = adapter.place_order({
        "instrument": "EURUSD", "side": "buy", "type": "market",
        "quantity": 0.3, "client_order_id": "ec-2",
    })
    assert response["ok"] and response["status"] == "filled"
    assert response["fill"]["qty"] == 0.3 and response["fill"]["price"] == 1.08450

    sent = transport.sent[0]["payload"]
    assert sent["instrument"] == "EURUSD" and sent["side"] == "buy"
    assert sent["quantity"] == 0.3 and sent["clientOrderId"] == "ec-2"


def test_tradelocker_rejection_maps_to_the_taxonomy():
    transport = FixtureTransport([TL_REJECT])
    adapter = TradeLockerAdapter(transport)
    response = adapter.place_order({
        "instrument": "EURUSD", "side": "buy", "type": "market", "quantity": 9.0})
    assert not response["ok"]
    assert response["normalized"] == "insufficient-margin"


def test_tradelocker_positions_and_capability():
    transport = FixtureTransport([TL_POSITIONS])
    adapter = TradeLockerAdapter(transport)
    truth = adapter.venue_truth()
    assert truth["truth_label"] == "declared"
    assert truth["positions"][0]["qty"] == 0.3

    decl = TradeLockerAdapter.capability.to_dict()
    assert decl["venue"] == "tradelocker"
    assert decl["oco"] == "native" and decl["attached_protections"] is True
    assert decl["hedging"] is True


def test_tradelocker_unmapped_code():
    assert TradeLockerCodec().map_error("NOVEL") == "unknown-NOVEL"


# -- both adapters register in the venue catalog (§45.2) ----------------------

def test_venue_catalog_lists_the_demand_gated_venues():
    from app.venues import get_adapter_registry

    registry = get_adapter_registry()
    assert set(registry.slugs()) >= {"paper", "mt5", "matchtrader", "tradelocker"}
    assert registry.declaration("matchtrader")["venue"] == "matchtrader"
    assert registry.declaration("tradelocker")["venue"] == "tradelocker"
