"""Fixer step: concrete SQL + pandas remediation for each issue.

Suggestions only — nothing here mutates source data. `preview_fixes`
applies the safe, mechanical fixes to an in-memory copy (dry-run) and
reports how many rows each would change.
"""
from __future__ import annotations

import pandas as pd

from .models import Issue


def _sql_for(issue: Issue, table: str) -> str:
    col = issue.column
    kind = issue.issue_type
    if kind == "duplicate_rows":
        return (f"-- keep one copy of each row\n"
                f"DELETE FROM {table} WHERE rowid NOT IN "
                f"(SELECT MIN(rowid) FROM {table} GROUP BY {col if col != '*' else 'ALL_COLUMNS'});")
    if kind == "duplicate_ids":
        return (f"-- inspect, then keep the latest record per id\n"
                f"SELECT {col}, COUNT(*) AS n FROM {table} GROUP BY {col} HAVING COUNT(*) > 1;")
    if kind == "missing_values":
        return (f"-- quarantine for source-system follow-up; do not silently invent values\n"
                f"SELECT * FROM {table} WHERE {col} IS NULL OR TRIM({col}) = '';")
    if kind == "invalid_email":
        return (f"UPDATE {table} SET {col} = LOWER(TRIM({col}))\n"
                f"WHERE {col} NOT LIKE '%_@_%._%';  -- then re-validate / quarantine the rest")
    if kind in ("invalid_date", "future_date"):
        return (f"SELECT * FROM {table} WHERE {col} IS NULL\n"
                f"   OR DATE({col}) IS NULL OR DATE({col}) > CURRENT_DATE;  -- quarantine & fix at source")
    if kind == "volume_anomaly":
        return ("-- check the ingestion job / feed for the low-volume period before backfilling\n"
                f"SELECT DATE_TRUNC('month', {col}) AS month, COUNT(*) FROM {table} GROUP BY 1 ORDER BY 1;")
    if kind in ("invalid_number", "non_positive_amount", "amount_outliers"):
        return (f"SELECT * FROM {table} WHERE {col} IS NULL OR {col} <= 0\n"
                f"ORDER BY {col} DESC;  -- review extremes manually; never auto-delete money rows")
    if kind in ("invalid_category", "inconsistent_category_format"):
        return (f"UPDATE {table} SET {col} = LOWER(TRIM({col}));\n"
                f"-- then map remaining unexpected values to the canonical list")
    if kind == "referential_integrity":
        return (f"SELECT t.* FROM {table} t LEFT JOIN reference_table r\n"
                f"  ON t.{col} = r.{col} WHERE r.{col} IS NULL;  -- orphaned rows to investigate")
    return f"-- review rows flagged for {kind} in {table}.{col}"


def _pandas_for(issue: Issue) -> str:
    col = issue.column
    kind = issue.issue_type
    if kind == "duplicate_rows":
        return "df = df.drop_duplicates(keep='first')"
    if kind == "duplicate_ids":
        return f"dupes = df[df.duplicated('{col}', keep=False)].sort_values('{col}')"
    if kind == "missing_values":
        return f"missing = df[df['{col}'].isna() | (df['{col}'].astype(str).str.strip() == '')]"
    if kind == "invalid_email":
        return f"df['{col}'] = df['{col}'].str.strip().str.lower()"
    if kind in ("invalid_date", "future_date"):
        return f"parsed = pd.to_datetime(df['{col}'], errors='coerce', format='mixed')"
    if kind in ("invalid_category", "inconsistent_category_format"):
        return f"df['{col}'] = df['{col}'].astype(str).str.strip().str.lower()"
    if kind in ("invalid_number", "non_positive_amount", "amount_outliers"):
        return f"amounts = pd.to_numeric(df['{col}'], errors='coerce')"
    if kind == "referential_integrity":
        return f"orphans = df[~df['{col}'].isin(reference['{col}'])]"
    return f"# inspect df['{col}']"


def suggest_fixes(issues: list[Issue], table: str = "transactions") -> list[Issue]:
    for issue in issues:
        issue.suggested_sql = _sql_for(issue, table)
        issue.suggested_pandas = _pandas_for(issue)
    return issues


def preview_fixes(df: pd.DataFrame) -> dict[str, int]:
    """Dry-run the safe mechanical fixes on a copy; report rows changed."""
    work = df.copy()
    preview: dict[str, int] = {}

    before = len(work)
    work = work.drop_duplicates(keep="first")
    preview["duplicate_rows_removed"] = before - len(work)

    normalised = 0
    for col in work.columns:
        if work[col].dtype == object and work[col].nunique(dropna=True) <= 30:
            cleaned = work[col].astype("string").str.strip()
            # Lower-case category-like columns, but not currency (USD is
            # canonical upper-case) or IDs.
            if col.lower() not in ("currency",) and not col.lower().endswith("_id"):
                cleaned = cleaned.str.lower()
            changed = int((cleaned.fillna("") != work[col].astype("string").fillna("")).sum())
            normalised += changed
            work[col] = cleaned
    preview["category_values_normalised"] = normalised
    preview["rows_after_preview"] = len(work)
    return preview
