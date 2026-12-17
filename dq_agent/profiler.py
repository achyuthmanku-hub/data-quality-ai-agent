"""Profiler step: describe the dataset before judging it."""
from __future__ import annotations

from typing import Any

import pandas as pd


def profile_dataframe(df: pd.DataFrame) -> dict[str, Any]:
    columns: dict[str, Any] = {}
    for col in df.columns:
        series = df[col]
        info: dict[str, Any] = {
            "dtype": str(series.dtype),
            "nulls": int(series.isna().sum()),
            "null_pct": round(100.0 * float(series.isna().mean()), 2) if len(df) else 0.0,
            "distinct": int(series.nunique(dropna=True)),
        }
        numeric = pd.to_numeric(series, errors="coerce")
        if numeric.notna().sum() >= max(10, 0.8 * len(df)) and len(df):
            info["min"] = float(numeric.min())
            info["max"] = float(numeric.max())
            info["mean"] = round(float(numeric.mean()), 2)
            info["median"] = float(numeric.median())
        columns[str(col)] = info
    return {"rows": int(len(df)), "columns": int(len(df.columns)), "column_profiles": columns}
