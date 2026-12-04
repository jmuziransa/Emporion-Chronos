from ..schemas import AnalystReport
from ..llm_client import LLMClient
import json

class BearResearcher:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    async def research(self, symbol: str, reports: list) -> dict:
        prompt = f"Based on these analyst reports for {symbol}, make a bearish case: {json.dumps(reports)}"
        response = self.llm.chat([{"role": "system", "content": "You are a bearish researcher. Output JSON with recommendation, rationale, confidence keys."}, {"role": "user", "content": prompt}])
        try:
            return json.loads(response)
        except:
            return {"recommendation": "bearish", "rationale": f"Bearish case for {symbol} based on risk factors", "confidence": 0.5, "key_points": ["Overbought conditions", "Regulatory risks", "Market uncertainty"]}
