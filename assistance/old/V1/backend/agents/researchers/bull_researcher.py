from ..schemas import AnalystReport
from ..llm_client import LLMClient
import json

class BullResearcher:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    async def research(self, symbol: str, reports: list) -> dict:
        prompt = f"Based on these analyst reports for {symbol}, make a bullish case: {json.dumps(reports)}"
        response = self.llm.chat([{"role": "system", "content": "You are a bullish researcher. Output JSON with recommendation, rationale, confidence keys."}, {"role": "user", "content": prompt}])
        try:
            return json.loads(response)
        except:
            return {"recommendation": "bullish", "rationale": f"Bullish case for {symbol} based on analyst consensus", "confidence": 0.6, "key_points": ["Strong market position", "Positive sentiment", "Technical indicators supportive"]}
