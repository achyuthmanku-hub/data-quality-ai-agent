"""Data Quality AI Agent CLI.

Examples:
    python generate_sample_data.py
    python main.py --input data/sample_transactions.csv \
        --reference data/sample_customers.csv --out examples/sample_report.md --print
    python main.py --input data/sample_banking.db --table transactions \
        --reference-table customers
    python main.py --generate-sample --print     # generate + analyse in one go

Runs end-to-end with no API keys (deterministic mode). Set OPENAI_API_KEY
in the environment and pass --llm for optional LLM-rewritten explanations.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

import pandas as pd

from dq_agent.pipeline import run_pipeline
from dq_agent.report import grade, render_markdown


def load_table(path: Path, table: str) -> pd.DataFrame:
    if path.suffix.lower() in {".db", ".sqlite", ".sqlite3"}:
        with sqlite3.connect(path) as conn:
            return pd.read_sql_query(f'SELECT * FROM "{table}"', conn)
    return pd.read_csv(path, dtype=str, keep_default_na=False).replace("", pd.NA)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Data Quality AI Agent")
    parser.add_argument("--input", default="data/sample_transactions.csv",
                        help="CSV or SQLite file to analyse")
    parser.add_argument("--table", default="transactions", help="Table name for SQLite input")
    parser.add_argument("--reference", help="Optional reference CSV for referential checks")
    parser.add_argument("--reference-table", help="Reference table inside the same SQLite file")
    parser.add_argument("--reference-key", default="customer_id")
    parser.add_argument("--out", help="Write the markdown report to this path")
    parser.add_argument("--print", action="store_true", dest="print_report",
                        help="Print the full markdown report to stdout")
    parser.add_argument("--generate-sample", action="store_true",
                        help="Regenerate the synthetic sample data first")
    parser.add_argument("--llm", action="store_true",
                        help="Optional: rewrite explanations with an LLM "
                             "(needs OPENAI_API_KEY in env; falls back to deterministic)")
    args = parser.parse_args(argv)

    if args.generate_sample:
        import generate_sample_data
        generate_sample_data.main()

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Input not found: {input_path}\n"
              "Run `python generate_sample_data.py` first, or pass --generate-sample.",
              file=sys.stderr)
        return 1

    df = load_table(input_path, args.table)
    # Amount-like columns should be numeric for outlier checks; CSV loads as text.
    for col in df.columns:
        if any(t in col.lower() for t in ("amount", "price", "balance", "total")):
            df[col] = pd.to_numeric(df[col], errors="coerce")

    reference = None
    if args.reference:
        reference = load_table(Path(args.reference), args.table)
    elif args.reference_table:
        reference = load_table(input_path, args.reference_table)

    report, preview = run_pipeline(
        df, dataset_name=input_path.name, table=args.table,
        reference=reference, reference_key=args.reference_key, use_llm=args.llm)
    markdown = render_markdown(report, preview)

    print(f"Dataset: {report.dataset_name} — {report.total_rows:,} rows, "
          f"{report.total_columns} columns")
    print(f"Mode: {report.mode} (no API key needed)" if report.mode == "deterministic"
          else f"Mode: {report.mode}")
    print(f"Quality score: {report.quality_score:.1f}/100 ({grade(report.quality_score)})")
    print(f"Issues found: {len(report.issues)} {report.issues_by_severity()}")
    for issue in report.issues:
        print(f"  [{issue.severity:8s}] {issue.title}: "
              f"{issue.affected_rows:,} rows ({issue.affected_pct:.1f}%)")
    print(f"Safe-fix preview (dry-run): {preview}")

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(markdown, encoding="utf-8")
        print(f"Report written to {out_path}")
    if args.print_report:
        print("\n" + markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
