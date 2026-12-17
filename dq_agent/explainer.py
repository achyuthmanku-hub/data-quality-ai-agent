"""Explainer step: plain-English what / where / impact for every issue.

Deterministic templates are the default and need no API key. If
OPENAI_API_KEY is set in the environment, an optional LLM pass rewrites
the explanations; any failure silently falls back to the templates and
the report is labelled accordingly. Keys are never hardcoded.
"""
from __future__ import annotations

import json
import os
import urllib.request

from .models import Issue

_TEMPLATES: dict[str, tuple[str, str]] = {
    "duplicate_rows": (
        "{n} rows ({pct:.1f}%) are exact copies of an earlier row.",
        "Totals, counts and revenue are double-counted; dashboards overstate activity."),
    "duplicate_ids": (
        "{n} rows ({pct:.1f}%) reuse a '{col}' that already exists, so the ID is not unique.",
        "Joins fan out and one real record can be counted or updated multiple times."),
    "missing_values": (
        "{n} rows ({pct:.1f}%) have no value in '{col}'.",
        "Filters, joins and aggregations silently drop or misclassify these rows."),
    "invalid_email": (
        "{n} values ({pct:.1f}%) in '{col}' are not valid email addresses.",
        "Customer contact, statements and alerts will bounce for these records."),
    "invalid_date": (
        "{n} values ({pct:.1f}%) in '{col}' cannot be parsed as a date.",
        "Time-based reporting and ageing calculations exclude or misplace these rows."),
    "future_date": (
        "{n} rows ({pct:.1f}%) have a '{col}' in the future.",
        "Period reporting is distorted and the rows look like data-entry or timezone errors."),
    "volume_anomaly": (
        "One period has far fewer rows than its neighbours ({title}).",
        "A pipeline gap or missing feed is likely; trend comparisons will be misleading."),
    "invalid_number": (
        "{n} values ({pct:.1f}%) in '{col}' are not numbers.",
        "Sums and averages either fail or silently skip these rows."),
    "non_positive_amount": (
        "{n} rows ({pct:.1f}%) have a zero or negative '{col}'.",
        "Revenue/spend totals are understated and refunds may be mixed with purchases."),
    "amount_outliers": (
        "{n} rows ({pct:.1f}%) have an extreme '{col}' far above the normal range.",
        "Averages and risk models are skewed; check for decimal-point or test-data errors."),
    "invalid_category": (
        "{n} rows ({pct:.1f}%) have a '{col}' outside the expected set of values.",
        "Group-by reports fragment and downstream rules may not handle these values."),
    "inconsistent_category_format": (
        "The same '{col}' value appears with different casing/spelling, affecting {n} rows ({pct:.1f}%).",
        "One real category is split into several in reports and filters."),
    "referential_integrity": (
        "{n} rows ({pct:.1f}%) reference a '{col}' that does not exist in the reference table.",
        "Inner joins drop these rows; they may be orphaned or from a deleted/test account."),
    "empty_dataset": ("The dataset contains no rows.", "Nothing can be reported; check the upstream feed."),
}


def explain_deterministic(issues: list[Issue]) -> list[Issue]:
    for issue in issues:
        template, impact = _TEMPLATES.get(
            issue.issue_type,
            ("{n} rows ({pct:.1f}%) are affected in '{col}'.", "Review before using this data."))
        issue.explanation = template.format(
            n=issue.affected_rows, pct=issue.affected_pct,
            col=issue.column, title=issue.title)
        issue.business_impact = impact
    return issues


def explain_with_llm(issues: list[Issue]) -> bool:
    """Optional rewrite via OpenAI. Returns True only if it actually ran."""
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key or not issues:
        return False
    payload = {
        "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
        "messages": [
            {"role": "system", "content":
             "Rewrite each data-quality explanation in one plain-English sentence. "
             "Keep every number exactly as given. Reply with a JSON list of strings, "
             "one per issue, in order."},
            {"role": "user", "content": json.dumps(
                [{"title": i.title, "explanation": i.explanation} for i in issues])},
        ],
        "temperature": 0,
    }
    request = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.loads(response.read())
        rewritten = json.loads(body["choices"][0]["message"]["content"])
        if isinstance(rewritten, list) and len(rewritten) == len(issues):
            for issue, text in zip(issues, rewritten):
                if isinstance(text, str) and text.strip():
                    issue.explanation = text.strip()
            return True
    except Exception:
        return False  # deterministic explanations remain; never fail the run
    return False
