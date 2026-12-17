"""Generate a synthetic banking transactions dataset with planted DQ issues.

Fully synthetic — no real client data. Deterministic (fixed seed), so the
planted-issue counts below are reproducible and the tests can assert them.

Planted issues (on top of 2,000 clean rows):
  - 25 exact duplicate rows
  - 15 rows reusing an existing transaction_id (different amount)
  - 40 missing customer_email, 20 missing merchant_category
  - 30 invalid emails
  - 12 unparseable dates, 10 future dates
  - 18 zero/negative amounts, 8 extreme amount outliers
  - inconsistent categories: currency/status/channel casing + a few typos
  - 20 orphan customer_id values (no matching customer record)
  - a low-volume month (most of 2025-08 removed) as a volume anomaly
"""
from __future__ import annotations

import random
import sqlite3
from pathlib import Path

import pandas as pd

SEED = 42
BASE_ROWS = 2000
DATA_DIR = Path(__file__).parent / "data"

FIRST = ["Ava", "Liam", "Mia", "Noah", "Zoe", "Eli", "Ivy", "Omar", "Nina", "Raj"]
LAST = ["Smith", "Patel", "Garcia", "Kim", "Johnson", "Ali", "Brown", "Lee", "Sharma", "Davis"]
CATEGORIES = ["groceries", "fuel", "dining", "utilities", "shopping", "travel", "healthcare", "entertainment"]


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = random.Random(SEED)
    customers = pd.DataFrame([
        {"customer_id": f"CUST-{i:05d}",
         "customer_name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
         "customer_email": f"customer{i}@example.com"}
        for i in range(1, 401)
    ])

    rows = []
    for i in range(1, BASE_ROWS + 1):
        customer = customers.iloc[rng.randrange(len(customers))]
        month = rng.choice([5, 6, 7, 8, 9, 10])  # May-Oct 2025
        rows.append({
            "transaction_id": f"TXN-{i:06d}",
            "customer_id": customer["customer_id"],
            "account_id": f"ACCT-{rng.randint(1, 600):05d}",
            "transaction_date": f"2025-{month:02d}-{rng.randint(1, 28):02d}",
            "amount": round(rng.lognormvariate(3.6, 0.8), 2),
            "currency": rng.choice(["USD", "USD", "USD", "EUR", "GBP"]),
            "transaction_type": rng.choice(
                ["purchase", "purchase", "transfer", "deposit", "withdrawal", "fee", "refund"]),
            "channel": rng.choice(["mobile", "web", "branch", "atm", "card"]),
            "merchant_category": rng.choice(CATEGORIES),
            "customer_email": customer["customer_email"],
            "status": rng.choice(["completed", "completed", "completed", "pending", "failed", "reversed"]),
        })
    df = pd.DataFrame(rows)

    # Volume anomaly: drop most of August 2025 (a missing-feed month).
    august = df[df["transaction_date"].str.startswith("2025-08")]
    df = df.drop(august.sample(frac=0.85, random_state=SEED).index).reset_index(drop=True)

    def pick(n: int) -> list[int]:
        return rng.sample(range(len(df)), n)

    # Missing values
    df.loc[pick(40), "customer_email"] = None
    df.loc[pick(20), "merchant_category"] = None
    # Invalid emails
    for j, idx in enumerate(pick(30)):
        df.loc[idx, "customer_email"] = rng.choice(
            ["not-an-email", "missing@domain", "two@@example.com", "spaces in@example.com"])
    # Invalid / future dates
    for idx in pick(12):
        df.loc[idx, "transaction_date"] = rng.choice(["2025-13-40", "not-a-date", "32/01/2025"])
    for idx in pick(10):
        df.loc[idx, "transaction_date"] = "2099-01-15"
    # Bad amounts
    for idx in pick(18):
        df.loc[idx, "amount"] = rng.choice([0, -25.50, -199.99])
    for idx in pick(8):
        df.loc[idx, "amount"] = rng.choice([999999.99, 500000.00, 250000.00])
    # Inconsistent / invalid categories
    for idx in pick(60):
        df.loc[idx, "currency"] = rng.choice(["usd", "Usd", " USD", "eur"])
    for idx in pick(40):
        df.loc[idx, "status"] = rng.choice(["Completed", "COMPLETED", " completed"])
    for idx in pick(15):
        df.loc[idx, "channel"] = rng.choice(["Mobile App", "online", "PHONE"])
    for idx in pick(25):
        df.loc[idx, "merchant_category"] = rng.choice(["Groceries", "GROCERIES", "grocerys", "Dining "])
    # Orphan customers (referential issue)
    for j, idx in enumerate(pick(20)):
        df.loc[idx, "customer_id"] = f"CUST-9{j:04d}"
    # Duplicate transaction IDs (same ID, different amount)
    dup_id_rows = df.iloc[pick(15)].copy()
    dup_id_rows["amount"] = dup_id_rows["amount"] + 1.00
    # Exact duplicate rows
    exact_dupes = df.iloc[pick(25)].copy()

    df = pd.concat([df, dup_id_rows, exact_dupes], ignore_index=True)
    df = df.sample(frac=1.0, random_state=SEED).reset_index(drop=True)
    return df, customers


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    transactions, customers = build()
    transactions.to_csv(DATA_DIR / "sample_transactions.csv", index=False)
    customers.to_csv(DATA_DIR / "sample_customers.csv", index=False)
    with sqlite3.connect(DATA_DIR / "sample_banking.db") as conn:
        transactions.to_sql("transactions", conn, if_exists="replace", index=False)
        customers.to_sql("customers", conn, if_exists="replace", index=False)
    print(f"Wrote {len(transactions):,} transactions and {len(customers):,} customers "
          f"to {DATA_DIR} (CSV + SQLite). Synthetic data only.")


if __name__ == "__main__":
    main()
