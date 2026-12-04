"""AI engine — the agent committee, MCP gateway and guardrails supervisor.

``run_committee(topic, context)`` runs the five analyst agents over the
context in **two rounds**: round 1 produces independent opinions, round 2 lets
every agent see the others' stances and adjust (confidence shifts, occasional
concessions).  The verdict is a confidence-weighted vote with the risk agent
holding veto power — a veto forces the verdict non-bullish.

Everything is deterministic heuristics by default; when
``settings.ai_llm_endpoint`` is configured the theses are enriched via a
best-effort POST (3 s timeout, any failure silently falls back to
heuristics).  Results persist to ``ai_committee_runs`` and are broadcast as
``ai.verdict``.
"""
from __future__ import annotations

import asyncio
import contextlib
import json

import httpx

from ...database import Database, new_id, now
from ...events import EventBus
from . import agents, mcp
from .agents import _sign
from .guardrails import Guardrails


class AIEngine:
    """Agent committee + MCP gateway + guardrails."""

    name = "ai"

    def __init__(self, db: Database, bus: EventBus, brokers: dict | None = None,
                 settings_obj=None, hub=None):
        self.db = db
        self.bus = bus
        self.brokers = brokers or {}
        self.settings = settings_obj
        self.hub = hub
        self.started_at: str | None = None
        self.cycles = 0
        self.last_cycle_at: str | None = None
        self.last_error: str | None = None
        self._guardrails: Guardrails | None = None

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        if self.started_at is None:
            self.started_at = now()
            self.bus.emit(None, "engine.started",
                          {"engine": self.name, "at": self.started_at})

    async def stop(self) -> None:
        return None  # on-demand engine — no background task

    async def run_cycle(self) -> dict:
        """Supervision tick — the committee runs on demand, so this is a no-op."""
        self.cycles += 1
        self.last_cycle_at = now()
        return {"ok": True}

    # ------------------------------------------------------------ agents API
    def agents_info(self) -> list[dict]:
        """Agent registry for the UI (name, role, inputs)."""
        return agents.describe()

    def analyze(self, context: dict | None = None) -> list[dict]:
        """One independent round of opinions (no committee machinery)."""
        return agents.run_all(dict(context or {}))

    # ------------------------------------------------------------ committee
    async def run_committee(self, topic: str, context: dict | None = None,
                            user_id: str | None = None) -> dict:
        """Full committee deliberation: 2 rounds + verdict + persistence.

        The context is auto-enriched with sentiment/candles from the data
        engine (via the hub) when not supplied by the caller.
        """
        context = dict(context or {})
        try:
            self._enrich_context(context)
            round1 = agents.run_all(context)
            round2 = self._second_round(round1)
            verdict = self._verdict(round2)
            result = {
                "topic": str(topic or "market outlook"),
                "rounds": [round1, round2],
                "verdict": verdict,
                "agents": agents.describe(),
            }
            run_id = new_id()
            with contextlib.suppress(Exception):
                await self._llm_enrich(result)  # enrich BEFORE persisting (M4)
            with contextlib.suppress(Exception):
                self.db.execute(
                    "INSERT INTO ai_committee_runs(id,user_id,topic,context,"
                    "verdict,rounds,created_at) VALUES(?,?,?,?,?,?,?)",
                    (run_id, user_id or "", result["topic"],
                     self.db.j(_json_safe(context)), self.db.j(result["verdict"]),
                     self.db.j(_json_safe(result["rounds"])), now()))
            self.bus.emit(user_id, "ai.verdict", {
                "run_id": run_id, "topic": result["topic"], "verdict": verdict})
            return result
        except Exception as exc:  # noqa: BLE001 — committee must never raise
            self.last_error = f"{type(exc).__name__}: {exc}"
            return {"topic": str(topic or "market outlook"), "rounds": [[], []],
                    "verdict": {"stance": "neutral", "confidence": 0.0,
                                "votes": {"bullish": 0, "bearish": 0, "neutral": 0},
                                "risk_veto": False,
                                "thesis": f"committee failed: {self.last_error}"},
                    "agents": agents.describe(), "error": self.last_error}

    # ------------------------------------------------------------ context
    def _enrich_context(self, context: dict) -> None:
        """Best-effort context enrichment through the hub (never raises)."""
        if self.hub is None:
            return
        data = getattr(self.hub, "data", None)
        if data is None:
            return
        with contextlib.suppress(Exception):
            if "sentiment" not in context:
                getter = getattr(data, "combined_sentiment", None) \
                    or getattr(data, "sentiment", None)
                value = getter() if callable(getter) else getter
                if isinstance(value, dict):
                    context["sentiment"] = value
        with contextlib.suppress(Exception):
            symbol = context.get("symbol")
            if "candles" not in context and symbol:
                candles = data.latest(str(symbol), "1h", 200)
                if candles:
                    context["candles"] = candles

    def _second_round(self, round1: list[dict]) -> list[dict]:
        """Round 2 — agents see the group's round-1 stances and may adjust."""
        peer_score = sum(_sign(op.get("stance", "neutral"))
                         * float(op.get("confidence", 0.5)) for op in round1)
        out: list[dict] = []
        for op in round1:
            adj = dict(op)
            points = [str(k) for k in (op.get("key_points") or [])]
            mine = _sign(op.get("stance", "neutral"))
            confidence = float(op.get("confidence", 0.5))
            if peer_score != 0 and mine != 0:
                if mine * peer_score > 0:
                    adj["confidence"] = round(min(0.95, confidence + 0.05), 3)
                    points.append("Committee consensus reinforces my view.")
                elif abs(peer_score) > 1.5 and confidence < 0.6:
                    adj["stance"] = "bullish" if peer_score > 0 else "bearish"
                    adj["confidence"] = 0.5
                    points.append("Revised my stance after hearing the committee.")
                else:
                    adj["confidence"] = round(max(0.2, confidence - 0.08), 3)
                    points.append("Holding my stance despite dissent.")
            adj["key_points"] = points
            out.append(adj)
        return out

    def _verdict(self, round2: list[dict]) -> dict:
        """Weighted vote + risk veto -> the committee verdict."""
        votes = {"bullish": 0, "bearish": 0, "neutral": 0}
        score = 0.0
        for op in round2:
            stance = op.get("stance", "neutral")
            votes[stance] = votes.get(stance, 0) + 1
            score += _sign(stance) * float(op.get("confidence", 0.5))
        risk_op = next((o for o in round2 if o.get("agent") == "risk"), {})
        risk_veto = bool(risk_op.get("veto")) or (
            risk_op.get("stance") == "bearish"
            and float(risk_op.get("confidence", 0.0)) >= 0.8)

        stance = "bullish" if score > 0.5 else "bearish" if score < -0.5 \
            else "neutral"
        if risk_veto:
            stance = "bearish" if stance != "bearish" else stance
            confidence = float(risk_op.get("confidence", 0.85))
        else:
            confidence = min(0.95, 0.45 + abs(score) / (2 * max(1, len(round2))))

        lead = {}
        if round2:
            non_risk = [o for o in round2 if o.get("agent") != "risk"] or round2
            lead = max(non_risk, key=lambda o: float(o.get("confidence", 0.0)))
        thesis = str(lead.get("thesis") or "No dominant thesis emerged.")
        if risk_veto:
            thesis = f"RISK VETO — {risk_op.get('thesis', 'drawdown limit breached')}"

        return {
            "stance": stance,
            "confidence": round(max(0.0, min(0.95, confidence)), 3),
            "votes": votes,
            "risk_veto": risk_veto,
            "thesis": thesis,
        }

    # ------------------------------------------------------------ LLM hook
    async def _llm_enrich(self, result: dict) -> None:
        """Best-effort thesis enrichment via settings.ai_llm_endpoint."""
        endpoint = ""
        if self.settings:
            endpoint = str(getattr(self.settings, "ai_llm_endpoint", "") or "")
        if not endpoint:
            return

        def _post() -> dict | None:
            with httpx.Client(timeout=3.0) as client:
                resp = client.post(endpoint, json={
                    "topic": result["topic"],
                    "verdict": result["verdict"],
                    "opinions": result["rounds"][-1]})
                resp.raise_for_status()
                return resp.json()

        enriched = await asyncio.to_thread(_post)
        if not isinstance(enriched, dict):
            return
        theses = enriched.get("theses")
        if isinstance(theses, dict):
            for op in result["rounds"][-1]:
                extra = theses.get(op.get("agent", ""))
                if extra:
                    op["thesis"] = f"{op['thesis']} — {extra}"
        if enriched.get("verdict_thesis"):
            result["verdict"]["thesis"] = str(enriched["verdict_thesis"])

    # ------------------------------------------------------------ guardrails
    @property
    def guardrails(self) -> Guardrails:
        if self._guardrails is None:
            self._guardrails = Guardrails(self.db)
        return self._guardrails

    # ------------------------------------------------------------ MCP
    def tools_manifest(self) -> list[dict]:
        return mcp.tools_manifest()

    def invoke_tool(self, tool: str, args: dict | None = None) -> dict:
        """Synchronous dispatch (tests, scripts — see :meth:`invoke_tool_async`)."""
        return mcp.invoke(tool, args or {}, self.hub)

    async def invoke_tool_async(self, tool: str, args: dict | None = None) -> dict:
        """Async dispatch — the API path so engine coroutines are awaited."""
        return await mcp.invoke_async(tool, args or {}, self.hub)

    def committee_runs(self, user_id: str | None = None, limit: int = 50) -> list[dict]:
        """Persisted committee runs (newest first) for the UI."""
        if user_id:
            rows = self.db.query(
                "SELECT id,topic,verdict,created_at FROM ai_committee_runs "
                "WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
                (user_id, max(1, int(limit))))
        else:
            rows = self.db.query(
                "SELECT id,topic,verdict,created_at FROM ai_committee_runs "
                "ORDER BY created_at DESC LIMIT ?", (max(1, int(limit)),))
        out = []
        for r in rows:
            out.append({"id": r["id"], "topic": r["topic"],
                        "verdict": self.db.pj(r["verdict"], {}),
                        "created_at": r["created_at"]})
        return out

    # ------------------------------------------------------------ status
    def status(self) -> dict:
        runs = 0
        with contextlib.suppress(Exception):
            row = self.db.one("SELECT COUNT(*) AS n FROM ai_committee_runs")
            runs = int(row["n"]) if row else 0
        endpoint = ""
        if self.settings:
            endpoint = str(getattr(self.settings, "ai_llm_endpoint", "") or "")
        return {
            "engine": self.name,
            "name": self.name,
            "state": "running" if self.started_at else "idle",
            "agents": len(agents.REGISTRY),
            "committee_runs": runs,
            "llm_endpoint_configured": bool(endpoint),
            "mcp_tools": len(mcp.TOOL_NAMES),
            "started_at": self.started_at,
            "last_cycle_at": self.last_cycle_at,
            "last_error": self.last_error,
        }


def _json_safe(obj):
    """Best-effort JSON-safe deep copy (context/rounds go into TEXT columns)."""
    try:
        json.dumps(obj)
        return obj
    except (TypeError, ValueError):
        return json.loads(json.dumps(obj, default=str))
