# Data Quality AI Agent

> **AI agent that finds, explains, and suggests SQL fixes for data quality issues — without touching your source data.**
>
> On synthetic banking data (1,759 rows): **15 issues found (8 high severity), quality score 79.8/100**, dry-run preview of safe fixes, 10/10 tests passing. Runs with **no API keys**.
>
> See the full output: [examples/sample_report.md](examples/sample_report.md)

![Data Quality AI Agent output — quality score 79.8/100, 15 issues found](docs/output.svg)

## Web dashboard (try it in the browser)

```bash
pip install -r requirements-dashboard.txt
python dashboard.py            # then open http://127.0.0.1:8000
```

Upload a CSV (plus an optional reference CSV for orphan-ID checks), or
click **Use sample data**, and the dashboard shows the headline quality
score, issue counts by severity, an issue table, expandable details with
business impact and suggested SQL/pandas fixes, the safe-fix dry-run
preview, and a button to download the full markdown report.

Built with FastAPI + one static HTML page (vanilla JS, no build step, no
CDN) rather than Streamlit: a much lighter install, the stack AI
Engineer roles ask for, and a JSON API (`/api/sample`, `/api/analyze`)
that is easy to test. It reuses the exact same `dq_agent` pipeline as
the CLI — the sample data scores the identical **79.8/100, 15 issues**
in both. Uploaded files are processed in memory on your machine only;
nothing is stored or sent anywhere, and no API keys are required.
Dashboard dependencies live in `requirements-dashboard.txt` so the CLI
install stays pandas-only; versions are capped to keep Python 3.9+
supported.

An AI-agent-style workflow that audits a dataset the way a data analyst
would: it profiles the data, detects quality problems, explains each one
in plain English (what, where, how many rows, business impact), and
suggests a concrete SQL + pandas fix — **without ever mutating the
source data**. A dry-run preview shows what the safe mechanical fixes
would change.

Built as an AI Engineer portfolio project that leans on real data-analyst
strengths (SQL, pandas, banking data) instead of another generic chatbot.

## Problem

Bad data silently breaks dashboards, risk models, and customer contact:
duplicate transactions double-count revenue, orphan customer IDs vanish
in joins, a missing feed month looks like a business drop. Analysts
usually find these by hand, late. This agent finds them in one run and
hands back an explainable, prioritised report.

## Architecture

A fixed five-step agent workflow, each step a small testable module:

```
Profiler → Detector → Explainer → Fixer → Reporter
dq_agent/profiler.py   column types, nulls, distinct counts, numeric ranges
dq_agent/detectors.py  deterministic rules + statistics (see below)
dq_agent/explainer.py  plain-English what/impact; optional LLM rewrite
dq_agent/fixer.py      SQL + pandas remediation, dry-run preview
dq_agent/report.py     0–100 quality score + markdown report
dq_agent/pipeline.py   orchestrates the steps
main.py                CLI (CSV or SQLite input)
dashboard.py/.html     FastAPI web dashboard (upload CSV or sample data)
dq_agent/loading.py    shared CSV loading for CLI + dashboard
generate_sample_data.py synthetic banking data with planted issues
```

**Why not LangGraph?** The steps are a fixed sequence with no branching
or tool-choice for an LLM to make, so a graph framework would add
dependency weight and fragility without changing behaviour. Each step
has the same handoff shape a graph node would, so it can be lifted into
LangGraph later if conditional routing is ever needed. (The companion
Multi-Agent Report System project demonstrates LangGraph where it fits.)

**Deterministic vs LLM mode.** Detection is always deterministic rules
and statistics — reproducible, auditable, and it runs with **no API
keys**. Explanations are deterministic templates by default. Only if
`OPENAI_API_KEY` is set in the environment *and* `--llm` is passed does
an LLM rewrite the explanation wording (numbers are kept); any failure
falls back to the templates. The report labels which mode produced it.
No keys are hardcoded; see `.env.example` (placeholders only).

## What it detects

- Exact duplicate rows; duplicate primary-key-like IDs (foreign keys
  that legitimately repeat are not flagged)
- Missing / blank values per column
- Invalid email formats; unparseable dates; future dates
- Zero/negative amounts; non-numeric amounts; extreme outliers
  (far-out IQR fence, tuned for right-skewed spend)
- Unexpected category values and inconsistent casing/spelling
  (`USD` vs `usd`, `Groceries` vs `grocerys`)
- Referential integrity: IDs with no matching reference-table record
- Volume anomalies: a month with far fewer rows than its neighbours
  (a likely missing feed)

Checks are generic where possible and schema-aware by column name
(email / date / amount / `*_id` / category-like), so it works on an
arbitrary CSV/SQLite table, not only the bundled sample.

## How to run

```bash
cd data-quality-ai-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # only pandas

python generate_sample_data.py         # synthetic data -> data/ (CSV + SQLite)
python main.py --input data/sample_transactions.csv \
    --reference data/sample_customers.csv \
    --out examples/sample_report.md --print

# or straight from SQLite:
python main.py --input data/sample_banking.db --table transactions \
    --reference-table customers

# tests (stdlib unittest, no extra dependency):
python -m unittest discover -s tests -v
```

Point `--input` at your own CSV/SQLite file to audit real data; add
`--reference` / `--reference-table` for referential checks.

## Sample output (real run on the bundled synthetic data)

The sample generator plants known issues in synthetic banking
transactions (2,000 clean rows, most of Aug 2025 removed, then
duplicates/errors injected; fixed seed, fully reproducible).
Actual run result — see `examples/sample_report.md` for the full report:

- **1,759 rows, 11 columns; quality score 79.8/100 ("Fair")**
- **15 issues: 8 high, 4 medium, 3 low**, including:
  - 40 duplicate `transaction_id` rows (15 planted ID reuses + 25 exact duplicates)
  - 25 exact duplicate rows; 40 missing emails; 21 missing merchant categories
  - 20 orphan `customer_id` values with no customer record
  - 18 zero/negative amounts; 12 extreme amount outliers (8 planted)
  - 12 unparseable dates; 10 future dates; 30 invalid emails
  - Volume drop in 2025-08: 49 rows vs a 336-row monthly median
  - Inconsistent casing: currency (60 rows), status (40 rows),
    merchant category near-duplicates (18 rows)
- **Safe-fix preview (dry-run):** 25 duplicate rows would be removed,
  79 category values normalised, 1,734 rows after preview — source untouched
- SQLite input produces the identical result; **10/10 unit tests pass** (7 pipeline + 3 dashboard; dashboard
  tests skip if its optional dependencies are not installed),
  including exact planted-count assertions (25 duplicates, 20 orphans)
  and a clean-data frame scoring 100 with zero issues

## Limitations

- Rules are heuristic: column-name based schema awareness, a fixed
  vocabulary for the sample banking columns, and statistical outlier
  fences can flag legitimate large transactions — hence "review before
  running" on every suggested fix, and no automatic mutation.
- The quality score is a transparent weighted penalty, not a calibrated
  probability; use it to track improvement over time, not as an absolute.
- Volume-anomaly "rows affected" is an estimate of missing rows vs the
  monthly median, not observed bad rows.
- LLM mode only rewords explanations; it never decides what is an issue.
  It is untested here because no API key was available during development.
- Sample data is synthetic (`example.com` emails, invented customers).
  No real client data is included or needed.

## What this demonstrates for AI Engineer roles

- Agent workflow design with explicit, testable step handoffs
  (profile → detect → explain → fix → report)
- Knowing when *not* to use an LLM: deterministic, auditable detection
  with an optional, clearly-labelled LLM explanation layer
- Production-minded safety: dry-run previews, quarantine-over-delete
  remediation SQL, no source mutation, no hardcoded secrets
- Domain depth: banking transactions, referential integrity, volume /
  freshness monitoring, and business-impact explanations a stakeholder
  can act on
- Reproducibility: seeded synthetic data with planted issues, unit
  tests asserting exact detection counts, CSV + SQLite support
