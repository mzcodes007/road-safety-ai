"""Feature engineering shared by training and serving (one source of truth = no train/serve skew)."""
import numpy as np, pandas as pd
from config import FEATURES, SEG_FEATURES, FIXES


def time_flags(hour):
    h = np.asarray(hour)
    night = ((h >= 22) | (h <= 5)).astype(int)
    peak = (((h >= 8) & (h <= 10)) | ((h >= 17) & (h <= 20))).astype(int)
    return night, peak


def add_time_features(df, hour, weather, weekend, month):
    """df: segment-level rows. hour/weather/weekend/month: scalars or arrays of len(df)."""
    n = len(df)
    hour = np.broadcast_to(np.asarray(hour), (n,)).astype(float)
    weather = np.broadcast_to(np.asarray(weather, dtype=object), (n,))
    month = np.broadcast_to(np.asarray(month), (n,))
    night, peak = time_flags(hour)
    out = df[SEG_FEATURES].copy().reset_index(drop=True)
    out["hour_sin"] = np.sin(2 * np.pi * hour / 24)          # cyclic encoding: 23:00 is close to 00:00
    out["hour_cos"] = np.cos(2 * np.pi * hour / 24)
    out["is_night"], out["is_peak"] = night, peak
    out["is_weekend"] = np.broadcast_to(np.asarray(weekend), (n,)).astype(int)
    out["monsoon"] = ((month >= 6) & (month <= 9)).astype(int)
    out["rain"] = (weather == "rain").astype(int)
    out["heavy_rain"] = (weather == "heavy_rain").astype(int)
    out["fog"] = (weather == "fog").astype(int)
    return out[FEATURES]


def apply_fixes(seg_df, fix_lists):
    """fix_lists: list (one per row) of fix keys applied to that segment. Returns a modified copy."""
    df = seg_df.copy().reset_index(drop=True)
    df[SEG_FEATURES] = df[SEG_FEATURES].astype(float)        # fixes can make integer columns fractional
    for i, keys in enumerate(fix_lists):
        for k in keys or ():
            fx = FIXES[k]
            for a, v in fx.get("set", {}).items(): df.at[i, a] = v
            for a, m in fx.get("mult", {}).items(): df.at[i, a] = df.at[i, a] * m
            for a, c in fx.get("cap", {}).items(): df.at[i, a] = min(df.at[i, a], c)
    return df


class CalibratedModel:
    """Wraps any fitted classifier with an isotonic calibrator fitted on a held-out year.
    Written by hand (instead of CalibratedClassifierCV) so it behaves the same on every sklearn version."""

    def __init__(self, model, iso, name):
        self.model, self.iso, self.name = model, iso, name

    def raw(self, X):
        return self.model.predict_proba(X)[:, 1]

    def predict_proba(self, X):
        p = np.clip(self.iso.predict(self.raw(X)), 1e-4, 1 - 1e-4)
        return np.column_stack([1 - p, p])
