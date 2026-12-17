"""Detector step: deterministic rules + statistics. No LLM, no API keys.

Checks are generic where possible and schema-aware by column name
(email / date / amount / *_id / category-like columns), so the agent works
on an arbitrary CSV/SQLite table, not only the bundled sample.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date

import pandas as pd

from .models import Issue

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# Canonical values for the sample banking schema; unknown columns are
# checked for case/whitespace inconsistency instead of a fixed vocabulary.
KNOWN_VOCABULARY: dict[str, set[str]] = {
    "currency": {"usd", "eur", "gbp"},  # compared after lower-casing
    "status": {"completed", "pending", "failed", "reversed"},
    "channel": {"mobile", "web", "branch", "atm", "card"},
    "transaction_type": {"purchase", "transfer", "deposit", "withdrawal", "fee", "refund"},
}


def _severity(pct: float, base: str = "medium") -> str:
    if pct >= 10:
        return "critical"
    if pct >= 3:
        return "high"
    if pct >= 0.5:
        return base
    return "low"


def _examples(values: pd.Series, limit: int = 5) -> list:
    seen: list = []
    for value in values.dropna().tolist():
        text = str(value)
        if text not in seen:
            seen.append(text)
        if len(seen) >= limit:
            break
    return seen


def detect_issues(
    df: pd.DataFrame,
    reference: pd.DataFrame | None = None,
    reference_key: str = "customer_id",
    today: date | None = None,
) -> list[Issue]:
    today = today or date.today()
    total = len(df)
    issues: list[Issue] = []
    if total == 0:
        return [Issue("empty_dataset", "*", 0, 0, "critical", "Dataset is empty")]

    # --- Exact duplicate rows -------------------------------------------------
    dup_mask = df.duplicated(keep="first")
    if dup_mask.any():
        n = int(dup_mask.sum())
        issues.append(Issue(
            "duplicate_rows", "*", n, total, _severity(100 * n / total, "high"),
            "Exact duplicate rows",
            examples=_examples(df.loc[dup_mask, df.columns[0]].astype(str)),
        ))

    for col in df.columns:
        name = str(col)
        lower = name.lower()
        series = df[col]
        as_text = series.astype("string")

        # --- Missing / blank values ------------------------------------------
        missing = series.isna() | (as_text.str.strip() == "")
        n_missing = int(missing.fillna(False).sum())
        if n_missing:
            issues.append(Issue(
                "missing_values", name, n_missing, total,
                _severity(100 * n_missing / total, "high"),
                f"Missing values in '{name}'",
            ))

        present = series[~missing.fillna(False)]

        # --- Duplicate identifiers -------------------------------------------
        # Only for primary-key-like IDs: foreign keys (customer_id on many
        # transactions) repeat legitimately, so require a high distinct ratio.
        if (lower.endswith("_id") or lower == "id") and len(present) \
                and present.nunique() / len(present) >= 0.8:
            dup_ids = present[present.duplicated(keep=False)]
            # Exact duplicate rows already counted; report repeated IDs beyond them.
            if len(dup_ids):
                n = int(present.duplicated(keep="first").sum())
                if n:
                    issues.append(Issue(
                        "duplicate_ids", name, n, total,
                        _severity(100 * n / total, "high"),
                        f"Duplicate '{name}' values",
                        examples=_examples(dup_ids.astype(str)),
                    ))

        # --- Invalid emails ----------------------------------------------------
        if "email" in lower:
            invalid = present[~present.astype(str).str.match(EMAIL_RE)]
            if len(invalid):
                issues.append(Issue(
                    "invalid_email", name, len(invalid), total,
                    _severity(100 * len(invalid) / total),
                    f"Invalid email format in '{name}'",
                    examples=_examples(invalid.astype(str)),
                ))

        # --- Dates: unparseable or in the future ------------------------------
        if "date" in lower or lower.endswith("_at"):
            parsed = pd.to_datetime(present, errors="coerce", format="mixed")
            bad = present[parsed.isna()]
            if len(bad):
                issues.append(Issue(
                    "invalid_date", name, len(bad), total,
                    _severity(100 * len(bad) / total, "high"),
                    f"Unparseable dates in '{name}'",
                    examples=_examples(bad.astype(str)),
                ))
            future = present[parsed.dt.date > today]
            if len(future):
                issues.append(Issue(
                    "future_date", name, len(future), total,
                    _severity(100 * len(future) / total, "high"),
                    f"Future dates in '{name}'",
                    examples=_examples(future.astype(str)),
                ))
            # Freshness / volume anomaly: a month with far fewer rows than peers.
            in_range = parsed[parsed.dt.date <= today]
            months = in_range.dt.to_period("M").value_counts().sort_index()
            if len(months) >= 4:
                median_volume = float(months.median())
                for period, count in months.items():
                    if count < 0.4 * median_volume:
                        issues.append(Issue(
                            "volume_anomaly", name, int(median_volume - count), total,
                            "medium",
                            f"Volume drop in {period} ({count} rows vs median {median_volume:.0f})",
                            examples=[str(period)],
                        ))

        # --- Amounts: non-positive and statistical outliers --------------------
        if any(token in lower for token in ("amount", "price", "balance", "total")):
            numeric = pd.to_numeric(present, errors="coerce")
            non_numeric = present[numeric.isna()]
            if len(non_numeric):
                issues.append(Issue(
                    "invalid_number", name, len(non_numeric), total,
                    _severity(100 * len(non_numeric) / total, "high"),
                    f"Non-numeric values in '{name}'",
                    examples=_examples(non_numeric.astype(str)),
                ))
            valid = numeric.dropna()
            non_positive = valid[valid <= 0]
            if len(non_positive):
                issues.append(Issue(
                    "non_positive_amount", name, len(non_positive), total,
                    _severity(100 * len(non_positive) / total, "high"),
                    f"Zero or negative values in '{name}'",
                    examples=_examples(non_positive.astype(str)),
                ))
            positive = valid[valid > 0]
            if len(positive) >= 20:
                q1, q3 = positive.quantile(0.25), positive.quantile(0.75)
                upper = q3 + 6.0 * (q3 - q1)  # far-out fence; spend is right-skewed
                outliers = positive[positive > upper]
                if len(outliers):
                    issues.append(Issue(
                        "amount_outliers", name, len(outliers), total,
                        _severity(100 * len(outliers) / total),
                        f"Extreme outliers in '{name}' (above {upper:,.2f})",
                        examples=_examples(outliers.astype(str)),
                    ))

        # --- Categorical consistency -------------------------------------------
        if lower in KNOWN_VOCABULARY:
            allowed = KNOWN_VOCABULARY[lower]
            normalised = present.astype(str).str.strip().str.lower()
            invalid = present[~normalised.isin(allowed)]
            if len(invalid):
                issues.append(Issue(
                    "invalid_category", name, len(invalid), total,
                    _severity(100 * len(invalid) / total),
                    f"Unexpected values in '{name}'",
                    examples=_examples(invalid.astype(str)),
                ))
            # Same value, different casing/spacing (e.g. "USD" vs "usd ").
            # Affected = rows not using the most common (canonical) variant.
            variants: dict[str, Counter] = {}
            for raw in present.astype(str):
                variants.setdefault(raw.strip().lower(), Counter())[raw] += 1
            messy = {k: c for k, c in variants.items() if len(c) > 1}
            if messy:
                affected = sum(sum(c.values()) - c.most_common(1)[0][1]
                               for c in messy.values())
                issues.append(Issue(
                    "inconsistent_category_format", name, affected, total, "low",
                    f"Inconsistent casing/spacing in '{name}'",
                    examples=[sorted(v) for v in list(messy.values())[:3]],
                ))
        elif present.dtype == object and 1 < present.nunique() <= 30 and len(present) >= 50:
            # Generic near-duplicate categories: values equal after normalising.
            groups: dict[str, Counter] = {}
            for raw in present.astype(str):
                groups.setdefault(re.sub(r"[^a-z0-9]", "", raw.lower()), Counter())[raw] += 1
            messy = {k: c for k, c in groups.items() if len(c) > 1}
            if messy:
                affected = sum(sum(c.values()) - c.most_common(1)[0][1]
                               for c in messy.values())
                issues.append(Issue(
                    "inconsistent_category_format", name, int(affected), total, "low",
                    f"Near-duplicate category values in '{name}'",
                    examples=[sorted(c) for c in list(messy.values())[:3]],
                ))

    # --- Referential integrity against an optional reference table -------------
    if reference is not None and reference_key in df.columns and reference_key in reference.columns:
        known = set(reference[reference_key].dropna().astype(str))
        values = df[reference_key].dropna().astype(str)
        orphans = values[~values.isin(known)]
        if len(orphans):
            issues.append(Issue(
                "referential_integrity", reference_key, len(orphans), total,
                _severity(100 * len(orphans) / total, "high"),
                f"'{reference_key}' values with no matching reference record",
                examples=_examples(orphans),
            ))

    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    return sorted(issues, key=lambda i: (order[i.severity], -i.affected_rows))
