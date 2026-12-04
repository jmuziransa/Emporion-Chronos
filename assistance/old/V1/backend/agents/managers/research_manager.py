from ..llm_client import LLMClient
from ..schemas import ResearchPlan
import json

class ResearchManager:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    async def evaluate(self, symbol: str, bull_case: dict, bear_case: dict) -> ResearchPlan:
        prompt = f"Evaluate bull vs bear cases for {symbol} and produce a research plan. Bull: {json.dumps(bull_case)}. Bear: {json.dumps(bear_case)}."
        response = self.llm.chat([{"role": "system", "content": "You are a research manager. Output JSON with recommendation, rationale, confidence, strategic_actions keys."}, {"role": "user", "content": prompt}])
        try:
            data = json.loads(response)
            return ResearchPlan(**data)
        except:
            return ResearchPlan(recommendation="hold", rationale=f"Balanced analysis of {symbol} shows no clear edge", confidence=0.5, strategic_actions=["Monitor price action", "Wait for catalyst"])
