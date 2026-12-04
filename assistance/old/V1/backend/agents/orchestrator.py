import asyncio
import json
from typing import Dict, Optional, List, Any
from datetime import datetime

from .schemas import AnalystReport, ResearchPlan, PortfolioDecision, TraderProposal, PortfolioRating
from .llm_client import LLMClient
from .config import DEFAULT_CONFIG
from .trader import TraderAgent


class AgentOrchestrator:
    def __init__(self):
        self.llm = LLMClient(
            provider=DEFAULT_CONFIG["llm"]["provider"],
            api_key=DEFAULT_CONFIG["llm"]["api_key"],
            model=DEFAULT_CONFIG["llm"]["model"],
        )
        self.trader = TraderAgent(self.llm)
        self.analysts = []
        self.researchers = []
        self.debaters = []
        self.research_manager = None
        self.portfolio_manager = None
        self._running = False
        self._agents = {}
        self._results: Dict[str, Any] = {}

    def register_agent(self, agent):
        self._agents[agent.id] = agent

    def unregister_agent(self, agent_id: str):
        self._agents.pop(agent_id, None)

    def get_agent(self, agent_id: str):
        return self._agents.get(agent_id)

    def get_all_agents(self) -> list:
        return [a.to_dict() for a in self._agents.values()]

    async def start(self):
        self._running = True
        for agent in self._agents.values():
            await agent.start()

    async def stop(self):
        self._running = False
        for agent in self._agents.values():
            await agent.stop()

    async def propagate(self, symbol: str, timeframe: str = "1d") -> dict:
        """Run the full agent pipeline for a symbol. Returns all results."""
        results = {
            "symbol": symbol,
            "timeframe": timeframe,
            "timestamp": datetime.utcnow().isoformat(),
            "analyst_reports": [],
            "research_plan": None,
            "portfolio_decision": None,
            "trader_proposal": None,
        }

        # Step 1: Analyst reports (gather data from all sources)
        for analyst_id in [
            "market-1",
            "sentiment-1",
            "signal-1",
            "risk-1",
            "portfolio-1",
        ]:
            agent = self._agents.get(analyst_id)
            if agent and agent.status.value == "running":
                from .base import AgentMessage

                response = await agent.process(
                    AgentMessage(
                        sender_id="orchestrator",
                        recipient_id=analyst_id,
                        message_type="query",
                        payload={"symbol": symbol},
                    )
                )
                if response and response.payload:
                    results["analyst_reports"].append(
                        {"analyst": analyst_id, "data": response.payload}
                    )

        # Step 2: Generate research plan from analyst reports
        plan_prompt = (
            f"Create a research plan for {symbol} based on "
            f"{len(results['analyst_reports'])} analyst reports."
        )
        plan_response = self.llm.chat([
            {
                "role": "system",
                "content": (
                    "You are a research manager. Output a JSON research plan with "
                    "recommendation, rationale, confidence keys."
                ),
            },
            {"role": "user", "content": plan_prompt},
        ])
        try:
            plan_data = json.loads(plan_response)
        except Exception:
            plan_data = {
                "recommendation": "hold",
                "rationale": "Automated analysis",
                "confidence": 0.5,
                "strategic_actions": [],
            }
        results["research_plan"] = plan_data

        # Step 3: Portfolio decision
        decision_prompt = (
            f"Make a portfolio decision for {symbol}. "
            f"Research plan: {json.dumps(plan_data)}."
        )
        decision_response = self.llm.chat([
            {
                "role": "system",
                "content": (
                    "You are a portfolio manager. Output JSON with rating, "
                    "executive_summary, investment_thesis, price_target, "
                    "time_horizon, risk_level keys."
                ),
            },
            {"role": "user", "content": decision_prompt},
        ])
        try:
            decision_data = json.loads(decision_response)
        except Exception:
            decision_data = {
                "rating": "hold",
                "executive_summary": f"Analysis complete for {symbol}",
                "investment_thesis": "No strong signals detected",
                "risk_level": "moderate",
            }
        results["portfolio_decision"] = decision_data

        # Step 4: Trader proposal
        proposal = await self.trader.propose(symbol, plan_data, decision_data)
        results["trader_proposal"] = (
            proposal.model_dump()
            if hasattr(proposal, "model_dump")
            else {"action": "hold"}
        )

        self._results[symbol] = results
        return results

    def get_results(self, symbol: str) -> Optional[dict]:
        return self._results.get(symbol)
