# Strategies Directory

## How to Create a New Strategy

1. Create a new Python file in this folder, e.g. `my_strategy.py`
2. Implement the `generate_signal` function with the exact signature below.
3. The file must be importable (no syntax errors).
4. Add the strategy to `config.json` under "strategies" list.

## Required Function Structure

```python
def generate_signal(market_data: dict) -> dict:
    """
    Generate trading signal based on market data.
    
    Args:
        market_data: dict containing:
            - 'symbol': str
            - 'current_price': float
            - 'ohlc': dict with 'M5', 'H1' etc. containing DataFrames
            - 'open_positions': list
            - 'tick': dict (last tick data)
    
    Returns:
        dict with:
        {
            "signal": "BUY" | "SELL" | None,
            "sl": float | None,
            "tp": float | None,
            "strategy_id": str,
            "confidence": float (0.0-1.0)
        }
    """
    # Your logic here
    return {
        "signal": "BUY",
        "sl": None,
        "tp": None,
        "strategy_id": "my_strategy_01",
        "confidence": 0.75
    }
```

## Input/Output Format
- **Input**: Comprehensive market_data dict from Monitor
- **Output**: ONLY signal dict. No trading execution.
- Strategies run independently.

## Risk Expectations
- Provide reasonable SL/TP if possible (Risk Engine will intelligently adjust)
- For reversal strategies, set `"require_htf_alignment": false` in config
- Keep computations lightweight for <1s cycle

## Examples
See `scalp_strategy.py` and `trend_strategy.py`
