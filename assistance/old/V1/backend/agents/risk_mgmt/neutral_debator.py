from ..llm_client import LLMClient
import json

class NeutralDebator:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    async def debate(self, symbol: str, proposal: dict) -> dict:
        prompt = f"Provide a balanced neutral analysis of {symbol}. Proposal: {json.dumps(proposal)}"
        response = self.llm.chat([{"role": "system", "content": "You are a balanced analyst. Output JSON with stance, reasoning, risk_tolerance keys."}, {"role": "user", "content": prompt}])
        try:
            return json.loads(response)
        except:
            return {"stance": "neutral", "reasoning": f"Weighing both sides for {symbol}. Recommend waiting for clearer signals.", "risk_tolerance": "medium", "max_allocation": 15}
