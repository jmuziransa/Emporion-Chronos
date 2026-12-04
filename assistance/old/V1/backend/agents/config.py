import os

DEFAULT_CONFIG = {
    "llm": {
        "provider": os.getenv("LLM_PROVIDER", "openai"),
        "api_key": os.getenv("OPENAI_API_KEY", ""),
        "model": os.getenv("LLM_MODEL", "gpt-4o"),
    },
    "debate": {
        "rounds": 2,
        "min_rounds": 1,
    },
    "analysis": {
        "max_news_items": 10,
        "max_social_posts": 50,
        "technical_periods": [14, 20, 50, 200],
    },
    "portfolio": {
        "max_allocation_pct": 40,
        "min_confidence": 0.3,
    },
    "polymarket": {
        "enabled": True,
        "max_markets": 20,
    },
}
