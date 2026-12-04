import json

from .schemas import TraderProposal, TraderAction
from .llm_client import LLMClient


class TraderAgent:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    async def propose(
        self, symbol: str, research_plan: dict, portfolio_decision: dict
    ) -> TraderProposal:
        prompt = (
            f"Based on the analysis for {symbol}, generate a trading proposal. "
            f"Research: {research_plan}. Portfolio decision: {portfolio_decision}."
        )
        response = self.llm.chat([
            {
                "role": "system",
                "content": "You are a professional trader. Output JSON only.",
            },
            {"role": "user", "content": prompt},
        ])
        try:
            data = json.loads(response)
            return TraderProposal(
                action=TraderAction(data.get("action", "hold")),
                symbol=symbol,
                quantity=data.get("quantity", 0),
                confidence=data.get("confidence", 0.5),
                reasoning=data.get("reasoning", ""),
            )
        except Exception:
            return TraderProposal(
                action=TraderAction.HOLD,
                symbol=symbol,
                reasoning="Could not parse LLM response",
            )
