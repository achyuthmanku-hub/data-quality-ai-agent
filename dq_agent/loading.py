"""Shared CSV loading / preparation for the CLI and the dashboard.

CSV is read as text first (so IDs, dates and categories keep their raw
form for format checks, and blank cells become NA), then amount-like
columns are converted to numeric for the outlier / non-positive checks.
"""
from __future__ import annotations

import io

import pandas as pd

_AMOUNT_HINTS = ("amount", "price", "balance", "total")


def prepare_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Convert amount-like columns to numeric in place; return the frame."""
    for col in df.columns:
        if any(hint in str(col).lower() for hint in _AMOUNT_HINTS):
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def load_csv_bytes(data: bytes) -> pd.DataFrame:
    """Parse uploaded CSV bytes the same way the CLI parses a CSV file."""
    df = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False)
    return prepare_dataframe(df.replace("", pd.NA))
