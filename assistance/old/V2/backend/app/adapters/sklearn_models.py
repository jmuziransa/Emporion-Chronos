"""sclearn models — the ML adapter that actually RUNS today.

sklearn is part of the base install (requirements include it), so this module
mirrors the quant engine's ``ml.py`` contract without any optional deps:

``train_predict(df, horizon)``:
  * features  — momentum, volatility, z-score + rsi-ish rolling stats computed
    in pure pandas from the candle ``close`` series;
  * label     — sign of the forward ``horizon``-bar return;
  * model     — GradientBoostingClassifier (fallback LogisticRegression);
  * split     — chronological walk-forward (first 80% train / last 20% test);
  * returns   — accuracy/precision/recall, feature importances, predictions.
"""
from __future__ import annotations

from typing import Any


def available() -> bool:
    try:
        import sklearn  # noqa: F401, PLC0415
        return True
    except ImportError:
        return False


def _features(df) -> Any:
    """Build the feature matrix from a candles DataFrame (pure pandas)."""
    import numpy as np  # noqa: PLC0415 — part of the installed pandas stack
    import pandas as pd  # noqa: PLC0415

    close = pd.Series(df["close"], dtype=float)
    feats = pd.DataFrame(index=close.index)
    feats["ret1"] = close.pct_change()
    feats["ret5"] = close.pct_change(5)
    feats["mom10"] = close / close.shift(10) - 1.0
    feats["z20"] = (close - close.rolling(20).mean()) / close.rolling(20).std()
    feats["vol20"] = close.pct_change().rolling(20).std()
    delta = close.diff()
    up = delta.clip(lower=0).rolling(14).mean()
    down = (-delta.clip(upper=0)).rolling(14).mean()
    rs = up / down.replace(0, float("nan"))
    rsi = 100 - 100 / (1 + rs)
    # pure-gain runs -> 100, flat runs -> 50 (same convention as lab builder)
    pure_gain = (down == 0) & (up > 0)
    flat = (down == 0) & (up == 0)
    feats["rsi14"] = rsi.mask(pure_gain, 100.0).mask(flat, 50.0).fillna(50.0)
    feats["hl_range"] = (pd.Series(df["high"], dtype=float) -
                         pd.Series(df["low"], dtype=float)) / close
    return feats.dropna()


def train_predict(df, horizon: int = 12) -> dict[str, Any]:
    """Train a direction classifier and evaluate it walk-forward.

    Returns a structured result; never raises on bad input (returns
    ``{"ok": False, "error": ...}`` so jobs/API can record it).
    """
    if df is None or len(df) < 60:
        return {"ok": False, "error": "need >= 60 candles to train"}
    try:
        import numpy as np  # noqa: PLC0415, F401
        import pandas as pd  # noqa: PLC0415
        from sklearn.ensemble import GradientBoostingClassifier  # noqa: PLC0415
        from sklearn.linear_model import LogisticRegression  # noqa: PLC0415
        from sklearn.metrics import accuracy_score, precision_score, recall_score  # noqa: PLC0415
    except ImportError as exc:
        return {"ok": False, "error": f"sklearn unavailable: {exc}"}

    try:
        close = pd.Series(df["close"], dtype=float)
        feats = _features(df)
        fwd = (close.shift(-horizon) / close - 1.0).loc[feats.index]
        label = (fwd > 0).astype(int)
        mask = label.notna()
        x = feats[mask]
        y = label[mask].astype(int)
        if len(x) < 40:
            return {"ok": False, "error": "not enough labelled samples"}

        split = int(len(x) * 0.8)
        x_train, x_test = x.iloc[:split], x.iloc[split:]
        y_train, y_test = y.iloc[:split], y.iloc[split:]

        model = GradientBoostingClassifier(n_estimators=80, max_depth=3,
                                           random_state=7)
        try:
            model.fit(x_train, y_train)
        except Exception:  # noqa: BLE001 — tiny/degenerate sets
            model = LogisticRegression(max_iter=200)
            model.fit(x_train, y_train)

        pred = model.predict(x_test)
        importances = getattr(model, "feature_importances_", None)
        return {
            "ok": True,
            "model": type(model).__name__,
            "horizon": horizon,
            "train_samples": int(len(x_train)),
            "test_samples": int(len(x_test)),
            "accuracy": round(float(accuracy_score(y_test, pred)), 4),
            "precision": round(float(precision_score(
                y_test, pred, zero_division=0)), 4),
            "recall": round(float(recall_score(
                y_test, pred, zero_division=0)), 4),
            "feature_importances": {
                name: round(float(v), 4)
                for name, v in zip(x.columns, importances)
            } if importances is not None else {},
            "predictions": [int(p) for p in pred[-50:]],
        }
    except Exception as exc:  # noqa: BLE001 — structured failure, never crash
        return {"ok": False, "error": str(exc)}
