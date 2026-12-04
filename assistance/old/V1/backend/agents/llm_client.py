import os
import json
import requests
from typing import Optional


class LLMClient:
    def __init__(self, provider: str = "openai", api_key: str = "", model: str = ""):
        self.provider = provider
        self.api_key = api_key or os.getenv(f"{provider.upper()}_API_KEY", "")
        self.model = model or self._default_model()
        self.base_url = self._base_url()

    def _default_model(self) -> str:
        models = {
            "openai": "gpt-4o",
            "anthropic": "claude-3-5-sonnet-20241022",
            "google": "gemini-1.5-pro",
            "deepseek": "deepseek-chat",
            "xai": "grok-beta",
        }
        return models.get(self.provider, "gpt-4o")

    def _base_url(self) -> str:
        urls = {
            "openai": "https://api.openai.com/v1",
            "anthropic": "https://api.anthropic.com/v1",
            "deepseek": "https://api.deepseek.com/v1",
            "xai": "https://api.x.ai/v1",
        }
        return urls.get(self.provider, "https://api.openai.com/v1")

    def chat(self, messages: list, response_format: Optional[dict] = None) -> str:
        if not self.api_key:
            return self._mock_response(messages)
        try:
            body = {
                "model": self.model,
                "messages": messages,
                "temperature": 0.3,
            }
            if response_format:
                body["response_format"] = response_format

            if self.provider == "anthropic":
                body = {
                    "model": self.model,
                    "messages": [m for m in messages if m["role"] != "system"],
                    "system": next(
                        (m["content"] for m in messages if m["role"] == "system"), ""
                    ),
                    "max_tokens": 4096,
                }
                resp = requests.post(
                    f"{self.base_url}/messages",
                    json=body,
                    headers={
                        "x-api-key": self.api_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    timeout=60,
                )
                return resp.json().get("content", [{}])[0].get("text", "")

            resp = requests.post(
                f"{self.base_url}/chat/completions",
                json=body,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                timeout=60,
            )
            return resp.json().get("choices", [{}])[0].get("message", {}).get(
                "content", ""
            )
        except Exception as e:
            return self._mock_response(messages)

    def _mock_response(self, messages: list) -> str:
        prompt = " ".join(m.get("content", "") for m in messages[-3:])
        prompt_lower = prompt.lower()
        if "buy" in prompt_lower or "bullish" in prompt_lower:
            return '{"action": "buy", "confidence": 0.65, "reasoning": "Market conditions are favorable based on technical analysis."}'
        if "sell" in prompt_lower or "bearish" in prompt_lower:
            return '{"action": "sell", "confidence": 0.55, "reasoning": "Risk factors suggest caution at current levels."}'
        return '{"action": "hold", "confidence": 0.5, "reasoning": "Insufficient data for decisive action. Monitoring key levels."}'
