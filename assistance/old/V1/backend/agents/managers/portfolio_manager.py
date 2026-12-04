from ..llm_client import LLMClient
from ..schemas import PortfolioDecision, PortfolioRating
import json

class PortfolioManager:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    async def decide(self, symbol: str, research_plan: ResearchPlan, risk_views: list) -> PortfolioDecision:
        prompt = f"Make a portfolio decision for {symbol}. Research: {research_plan.model_dump() if hasattr(research_plan, 'model_dump') else str(research_plan)}. Risk views: {json.dumps(risk_views)}."
        response = self.llm.chat([{"role": "system", "content": "You are a portfolio manager. Output JSON with rating, executive_summary, investment_thesis, price_target, time_horizon, risk_level keys."}, {"role": "user", "content": prompt}])
        try:
            data = json.loads(response)
            return PortfolioDecision(**data)
        except:
            return PortfolioDecision(rating=PortfolioRating.HOLD, executive_summary=f"Holding position in {symbol} pending clearer signals", investment_thesis="Market conditions are mixed", risk_level="moderate", time_horizon="medium")
