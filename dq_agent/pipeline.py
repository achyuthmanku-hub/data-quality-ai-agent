"""Agent workflow: Profiler -> Detector -> Explainer -> Fixer -> Reporter.

A plain modular pipeline is used instead of LangGraph: the steps are a
fixed sequence with no branching or tool-choice for an LLM to make, so a
graph framework would add dependency weight and fragility without
changing behaviour. Each step is a small, separately testable function
with the same handoff shape a graph node would have, so it can be lifted
into LangGraph later if conditional routing is ever needed.
"""
from __future__ import annotations

import pandas as pd

from .detectors import detect_issues
from .explainer import explain_deterministic, explain_with_llm
from .fixer import preview_fixes, suggest_fixes
from .models import QualityReport
from .profiler import profile_dataframe
from .report import quality_score


def run_pipeline(
    df: pd.DataFrame,
    dataset_name: str = "dataset",
    table: str = "transactions",
    reference: pd.DataFrame | None = None,
    reference_key: str = "customer_id",
    use_llm: bool = False,
) -> tuple[QualityReport, dict[str, int]]:
    profile = profile_dataframe(df)                                   # 1. Profiler
    issues = detect_issues(df, reference=reference,
                           reference_key=reference_key)               # 2. Detector
    issues = explain_deterministic(issues)                            # 3. Explainer
    mode = "deterministic"
    if use_llm and explain_with_llm(issues):
        mode = "llm-assisted"
    issues = suggest_fixes(issues, table=table)                       # 4. Fixer
    preview = preview_fixes(df)
    report = QualityReport(                                           # 5. Reporter
        dataset_name=dataset_name,
        total_rows=len(df),
        total_columns=len(df.columns),
        quality_score=quality_score(issues),
        mode=mode,
        profile=profile,
        issues=issues,
    )
    return report, preview
