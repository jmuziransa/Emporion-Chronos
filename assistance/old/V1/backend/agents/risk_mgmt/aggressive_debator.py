from ..llm_client import LLMClient
import json

class AggressiveDebator:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    async def debate(self, symbol: str, proposal: dict) -> dict:
        prompt = f"Argue aggressively FOR taking a position in {symbol}. Proposal: {json.dumps(proposal)}"
        response = self.llm.chat([{"role": "system", "content": "You are an aggressive risk-taker. Output JSON with stance, reasoning, risk_tolerance keys."}, {"role": "user", "content": prompt}])
        try:
            return json.loads(response)
        except:
            return {"stance": "aggressive_for", "reasoning": f"High reward opportunity in {symbol}", "risk_tolerance": "high", "max_allocation": 40}
