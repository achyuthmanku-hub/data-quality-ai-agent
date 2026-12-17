"""Web dashboard for the Data Quality AI Agent.

Run:
    pip install -r requirements-dashboard.txt
    python dashboard.py            # then open http://127.0.0.1:8000

FastAPI + one static HTML page (dashboard.html, vanilla JS, no build
step, no CDN) was chosen over Streamlit: it is a much lighter install,
it is the stack AI Engineer job descriptions ask for, and the JSON API
can be tested headlessly. All analysis reuses dq_agent.pipeline — this
file only handles HTTP and serialisation.

Uploaded files are processed in memory on this machine only; nothing is
stored or sent anywhere. No API keys are required.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse

from dq_agent.loading import load_csv_bytes
from dq_agent.pipeline import run_pipeline
from dq_agent.report import grade, render_markdown

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB — plenty for a demo CSV

app = FastAPI(title="Data Quality AI Agent", docs_url=None, redoc_url=None)


def analyze_dataframe(
    df: pd.DataFrame,
    dataset_name: str,
    reference: Optional[pd.DataFrame] = None,
) -> dict:
    """Run the existing agent pipeline and serialise the result for the UI."""
    report, preview = run_pipeline(
        df, dataset_name=dataset_name, reference=reference)
    severity_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    severity_counts.update(report.issues_by_severity())
    return {
        "dataset_name": report.dataset_name,
        "total_rows": report.total_rows,
        "total_columns": report.total_columns,
        "quality_score": report.quality_score,
        "grade": grade(report.quality_score),
        "mode": report.mode,
        "issues_found": len(report.issues),
        "issues_by_severity": severity_counts,
        "issues": [
            {
                "severity": issue.severity,
                "issue_type": issue.issue_type,
                "title": issue.title,
                "column": issue.column,
                "affected_rows": issue.affected_rows,
                "affected_pct": round(issue.affected_pct, 1),
                "explanation": issue.explanation,
                "business_impact": issue.business_impact,
                "examples": [str(e) for e in issue.examples],
                "suggested_sql": issue.suggested_sql,
                "suggested_pandas": issue.suggested_pandas,
            }
            for issue in report.issues
        ],
        "preview": preview,
        "markdown_report": render_markdown(report, preview),
    }


def _load_sample() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Bundled synthetic sample; regenerate it if the CSVs are missing."""
    transactions_csv = DATA_DIR / "sample_transactions.csv"
    customers_csv = DATA_DIR / "sample_customers.csv"
    if not (transactions_csv.exists() and customers_csv.exists()):
        import generate_sample_data

        generate_sample_data.main()
    transactions = load_csv_bytes(transactions_csv.read_bytes())
    customers = load_csv_bytes(customers_csv.read_bytes())
    return transactions, customers


async def _read_upload(upload: UploadFile, label: str) -> pd.DataFrame:
    data = await upload.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"{label} is larger than 25 MB.")
    if not data.strip():
        raise HTTPException(400, f"{label} is empty.")
    try:
        return load_csv_bytes(data)
    except Exception as exc:  # pandas raises several parse error types
        raise HTTPException(400, f"Could not parse {label} as CSV: {exc}")


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse((BASE_DIR / "dashboard.html").read_text(encoding="utf-8"))


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/sample")
def sample() -> JSONResponse:
    transactions, customers = _load_sample()
    return JSONResponse(analyze_dataframe(
        transactions, "sample_transactions.csv (synthetic)", reference=customers))


@app.post("/api/analyze")
async def analyze(
    file: Optional[UploadFile] = File(default=None),
    reference_file: Optional[UploadFile] = File(default=None),
    use_sample: bool = Form(default=False),
) -> JSONResponse:
    if use_sample or file is None or not file.filename:
        return sample()
    df = await _read_upload(file, "Uploaded file")
    reference = None
    if reference_file is not None and reference_file.filename:
        reference = await _read_upload(reference_file, "Reference file")
    return JSONResponse(analyze_dataframe(df, file.filename, reference=reference))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
