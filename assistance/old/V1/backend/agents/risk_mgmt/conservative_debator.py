from ..llm_client import LLMClient
import json

class ConservativeDebator:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    async def debate(self, symbol: str, proposal: dict) -> dict:
        prompt = f"Argue conservatively AGAINST taking a position in {symbol}. Proposal: {json.dumps(proposal)}"
        response = self.llm.chat([{"role": "system", "content": "You are a conservative risk manager. Output JSON with stance, reasoning, risk_tolerance keys."}, {"role": "user", "content": prompt}])
        try:
            return json.loads(response)
        except:
            return {"stance": "conservative_against", "reasoning": f"Risk factors outweigh potential gains in {symbol}", "risk_tolerance": "low", "max_allocation": 5}
