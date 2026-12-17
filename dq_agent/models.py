from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Issue:
    """One detected data-quality problem."""

    issue_type: str          # e.g. "missing_values", "invalid_email"
    column: str              # column name, or "*" for whole-table issues
    affected_rows: int
    total_rows: int
    severity: str            # "critical" | "high" | "medium" | "low"
    title: str
    explanation: str = ""    # plain-English, filled by the Explainer step
    business_impact: str = ""
    suggested_sql: str = ""  # filled by the Fixer step
    suggested_pandas: str = ""
    examples: list[Any] = field(default_factory=list)

    @property
    def affected_pct(self) -> float:
        return 100.0 * self.affected_rows / self.total_rows if self.total_rows else 0.0


@dataclass
class QualityReport:
    dataset_name: str
    total_rows: int
    total_columns: int
    quality_score: float     # 0-100
    mode: str                # "deterministic" or "llm-assisted"
    profile: dict[str, Any]
    issues: list[Issue] = field(default_factory=list)

    def issues_by_severity(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for issue in self.issues:
            counts[issue.severity] = counts.get(issue.severity, 0) + 1
        return counts

    def issues_by_type(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for issue in self.issues:
            counts[issue.issue_type] = counts.get(issue.issue_type, 0) + issue.affected_rows
        return counts
