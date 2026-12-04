"""Quant ML — walk-forward gradient-boosted direction prediction.

`train_predict(df, target_horizon)` builds the factor feature matrix, labels
each bar with the sign of the forward N-bar return, splits walk-forward
(first 70% train / last 30% test — never shuffled) and fits a small
GradientBoostingClassifier (max_depth=3, n_estimators=50, random_state=42).
Returns accuracy / precision / recall / feature importances / split sizes.
No torch, no deep learning — deliberately small and reproducible.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from . import factors as factors_mod

__all__ = ["build_features", "train_predict", "ML_FEATURES"]

ML_FEATURES = ["momentum_3", "momentum_6", "momentum_12", "reversal_5",
               "volatility_20", "volume_20"]


def build_features(df: pd.DataFrame, names: list[str] | None = None) -> pd.DataFrame:
    """Feature matrix (one column per factor, NaN warmup rows dropped)."""
    feats = factors_mod.compute_factors(df, names or ML_FEATURES)
    return feats.dropna()


def train_predict(df: pd.DataFrame, target_horizon: int = 5,
                  features: list[str] | None = None) -> dict:
    """Train + evaluate the direction model. Never raises on degenerate
    input — returns {"ok": False, "note": ...} instead."""
    if not isinstance(df, pd.DataFrame) or df.empty:
        return {"ok": False, "note": "no data", "accuracy": 0.0, "precision": 0.0,
                "recall": 0.0, "feature_importance": {}, "n_train": 0, "n_test": 0}
    horizon = max(int(target_horizon or 5), 1)

    feats = build_features(df, features)
    close = df["close"].astype(float)
    fwd = (close.shift(-horizon) / close - 1.0).reindex(feats.index)
    label = (fwd > 0).astype(int)
    label[fwd.isna()] = np.nan
    data = feats.copy()
    data["__label__"] = label
    data = data.dropna()
    if len(data) < 30:
        return {"ok": False, "note": "not enough labelled rows", "accuracy": 0.0,
                "precision": 0.0, "recall": 0.0, "feature_importance": {},
                "n_train": 0, "n_test": 0}

    split = int(len(data) * 0.7)               # walk-forward: first 70% train
    train, test = data.iloc[:split], data.iloc[split:]
    if train["__label__"].nunique() < 2 or test.empty:
        return {"ok": False, "note": "degenerate split (single class)", "accuracy": 0.0,
                "precision": 0.0, "recall": 0.0, "feature_importance": {},
                "n_train": int(len(train)), "n_test": int(len(test))}

    try:
        from sklearn.ensemble import GradientBoostingClassifier
        from sklearn.metrics import accuracy_score, precision_score, recall_score
    except ImportError:                        # pragma: no cover — sklearn is installed
        return {"ok": False, "note": "sklearn unavailable", "accuracy": 0.0,
                "precision": 0.0, "recall": 0.0, "feature_importance": {},
                "n_train": int(len(train)), "n_test": int(len(test))}

    feature_cols = [c for c in data.columns if c != "__label__"]
    model = GradientBoostingClassifier(max_depth=3, n_estimators=50, random_state=42)
    model.fit(train[feature_cols].to_numpy(), train["__label__"].to_numpy())
    preds = model.predict(test[feature_cols].to_numpy())
    y_true = test["__label__"].to_numpy()

    importance = model.feature_importances_
    return {
        "ok": True,
        "accuracy": round(float(accuracy_score(y_true, preds)), 4),
        "precision": round(float(precision_score(y_true, preds, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, preds, zero_division=0)), 4),
        "feature_importance": {c: round(float(w), 6) for c, w in
                               zip(feature_cols, importance)},
        "n_train": int(len(train)),
        "n_test": int(len(test)),
        "target_horizon": horizon,
    }
