# Data Quality Report — sample_transactions.csv

- **Rows:** 1,759  |  **Columns:** 11
- **Quality score:** 79.8 / 100 (Fair — fix high-severity issues before reporting)
- **Mode:** deterministic (rules + statistics, no API key needed)
- **Issues found:** 15 ({'high': 8, 'medium': 4, 'low': 3})

## Issue summary

| Severity | Issue | Column | Rows affected | % of rows |
|---|---|---|---:|---:|
| high | Duplicate 'transaction_id' values | `transaction_id` | 40 | 2.3% |
| high | Missing values in 'customer_email' | `customer_email` | 40 | 2.3% |
| high | Exact duplicate rows | `*` | 25 | 1.4% |
| high | Missing values in 'merchant_category' | `merchant_category` | 21 | 1.2% |
| high | 'customer_id' values with no matching reference record | `customer_id` | 20 | 1.1% |
| high | Zero or negative values in 'amount' | `amount` | 18 | 1.0% |
| high | Unparseable dates in 'transaction_date' | `transaction_date` | 12 | 0.7% |
| high | Future dates in 'transaction_date' | `transaction_date` | 10 | 0.6% |
| medium | Volume drop in 2025-08 (49 rows vs median 336) | `transaction_date` | 287 | 16.3% |
| medium | Invalid email format in 'customer_email' | `customer_email` | 30 | 1.7% |
| medium | Unexpected values in 'channel' | `channel` | 15 | 0.9% |
| medium | Extreme outliers in 'amount' (above 323.96) | `amount` | 12 | 0.7% |
| low | Inconsistent casing/spacing in 'currency' | `currency` | 60 | 3.4% |
| low | Inconsistent casing/spacing in 'status' | `status` | 40 | 2.3% |
| low | Near-duplicate category values in 'merchant_category' | `merchant_category` | 18 | 1.0% |

## Details, impact, and suggested fixes

### 1. [HIGH] Duplicate 'transaction_id' values

- **What:** 40 rows (2.3%) reuse a 'transaction_id' that already exists, so the ID is not unique.
- **Business impact:** Joins fan out and one real record can be counted or updated multiple times.
- **Examples:** `['TXN-000398', 'TXN-000944', 'TXN-001000', 'TXN-000938', 'TXN-001082']`

Suggested SQL (review before running — nothing was changed automatically):

```sql
-- inspect, then keep the latest record per id
SELECT transaction_id, COUNT(*) AS n FROM transactions GROUP BY transaction_id HAVING COUNT(*) > 1;
```

Suggested pandas:

```python
dupes = df[df.duplicated('transaction_id', keep=False)].sort_values('transaction_id')
```

### 2. [HIGH] Missing values in 'customer_email'

- **What:** 40 rows (2.3%) have no value in 'customer_email'.
- **Business impact:** Filters, joins and aggregations silently drop or misclassify these rows.

Suggested SQL (review before running — nothing was changed automatically):

```sql
-- quarantine for source-system follow-up; do not silently invent values
SELECT * FROM transactions WHERE customer_email IS NULL OR TRIM(customer_email) = '';
```

Suggested pandas:

```python
missing = df[df['customer_email'].isna() | (df['customer_email'].astype(str).str.strip() == '')]
```

### 3. [HIGH] Exact duplicate rows

- **What:** 25 rows (1.4%) are exact copies of an earlier row.
- **Business impact:** Totals, counts and revenue are double-counted; dashboards overstate activity.
- **Examples:** `['TXN-000944', 'TXN-000938', 'TXN-001218', 'TXN-001677', 'TXN-001600']`

Suggested SQL (review before running — nothing was changed automatically):

```sql
-- keep one copy of each row
DELETE FROM transactions WHERE rowid NOT IN (SELECT MIN(rowid) FROM transactions GROUP BY ALL_COLUMNS);
```

Suggested pandas:

```python
df = df.drop_duplicates(keep='first')
```

### 4. [HIGH] Missing values in 'merchant_category'

- **What:** 21 rows (1.2%) have no value in 'merchant_category'.
- **Business impact:** Filters, joins and aggregations silently drop or misclassify these rows.

Suggested SQL (review before running — nothing was changed automatically):

```sql
-- quarantine for source-system follow-up; do not silently invent values
SELECT * FROM transactions WHERE merchant_category IS NULL OR TRIM(merchant_category) = '';
```

Suggested pandas:

```python
missing = df[df['merchant_category'].isna() | (df['merchant_category'].astype(str).str.strip() == '')]
```

### 5. [HIGH] 'customer_id' values with no matching reference record

- **What:** 20 rows (1.1%) reference a 'customer_id' that does not exist in the reference table.
- **Business impact:** Inner joins drop these rows; they may be orphaned or from a deleted/test account.
- **Examples:** `['CUST-90016', 'CUST-90001', 'CUST-90008', 'CUST-90010', 'CUST-90005']`

Suggested SQL (review before running — nothing was changed automatically):

```sql
SELECT t.* FROM transactions t LEFT JOIN reference_table r
  ON t.customer_id = r.customer_id WHERE r.customer_id IS NULL;  -- orphaned rows to investigate
```

Suggested pandas:

```python
orphans = df[~df['customer_id'].isin(reference['customer_id'])]
```

### 6. [HIGH] Zero or negative values in 'amount'

- **What:** 18 rows (1.0%) have a zero or negative 'amount'.
- **Business impact:** Revenue/spend totals are understated and refunds may be mixed with purchases.
- **Examples:** `['0.0', '-25.5', '-199.99']`

Suggested SQL (review before running — nothing was changed automatically):

```sql
SELECT * FROM transactions WHERE amount IS NULL OR amount <= 0
ORDER BY amount DESC;  -- review extremes manually; never auto-delete money rows
```

Suggested pandas:

```python
amounts = pd.to_numeric(df['amount'], errors='coerce')
```

### 7. [HIGH] Unparseable dates in 'transaction_date'

- **What:** 12 values (0.7%) in 'transaction_date' cannot be parsed as a date.
- **Business impact:** Time-based reporting and ageing calculations exclude or misplace these rows.
- **Examples:** `['2025-13-40', '32/01/2025', 'not-a-date']`

Suggested SQL (review before running — nothing was changed automatically):

```sql
SELECT * FROM transactions WHERE transaction_date IS NULL
   OR DATE(transaction_date) IS NULL OR DATE(transaction_date) > CURRENT_DATE;  -- quarantine & fix at source
```

Suggested pandas:

```python
parsed = pd.to_datetime(df['transaction_date'], errors='coerce', format='mixed')
```

### 8. [HIGH] Future dates in 'transaction_date'

- **What:** 10 rows (0.6%) have a 'transaction_date' in the future.
- **Business impact:** Period reporting is distorted and the rows look like data-entry or timezone errors.
- **Examples:** `['2099-01-15']`

Suggested SQL (review before running — nothing was changed automatically):

```sql
SELECT * FROM transactions WHERE transaction_date IS NULL
   OR DATE(transaction_date) IS NULL OR DATE(transaction_date) > CURRENT_DATE;  -- quarantine & fix at source
```

Suggested pandas:

```python
parsed = pd.to_datetime(df['transaction_date'], errors='coerce', format='mixed')
```

### 9. [MEDIUM] Volume drop in 2025-08 (49 rows vs median 336)

- **What:** One period has far fewer rows than its neighbours (Volume drop in 2025-08 (49 rows vs median 336)).
- **Business impact:** A pipeline gap or missing feed is likely; trend comparisons will be misleading.
- **Examples:** `['2025-08']`

Suggested SQL (review before running — nothing was changed automatically):

```sql
-- check the ingestion job / feed for the low-volume period before backfilling
SELECT DATE_TRUNC('month', transaction_date) AS month, COUNT(*) FROM transactions GROUP BY 1 ORDER BY 1;
```

Suggested pandas:

```python
# inspect df['transaction_date']
```

### 10. [MEDIUM] Invalid email format in 'customer_email'

- **What:** 30 values (1.7%) in 'customer_email' are not valid email addresses.
- **Business impact:** Customer contact, statements and alerts will bounce for these records.
- **Examples:** `['spaces in@example.com', 'missing@domain', 'not-an-email', 'two@@example.com']`

Suggested SQL (review before running — nothing was changed automatically):

```sql
UPDATE transactions SET customer_email = LOWER(TRIM(customer_email))
WHERE customer_email NOT LIKE '%_@_%._%';  -- then re-validate / quarantine the rest
```

Suggested pandas:

```python
df['customer_email'] = df['customer_email'].str.strip().str.lower()
```

### 11. [MEDIUM] Unexpected values in 'channel'

- **What:** 15 rows (0.9%) have a 'channel' outside the expected set of values.
- **Business impact:** Group-by reports fragment and downstream rules may not handle these values.
- **Examples:** `['Mobile App', 'online', 'PHONE']`

Suggested SQL (review before running — nothing was changed automatically):

```sql
UPDATE transactions SET channel = LOWER(TRIM(channel));
-- then map remaining unexpected values to the canonical list
```

Suggested pandas:

```python
df['channel'] = df['channel'].astype(str).str.strip().str.lower()
```

### 12. [MEDIUM] Extreme outliers in 'amount' (above 323.96)

- **What:** 12 rows (0.7%) have an extreme 'amount' far above the normal range.
- **Business impact:** Averages and risk models are skewed; check for decimal-point or test-data errors.
- **Examples:** `['500000.0', '414.4', '616.36', '250000.0', '999999.99']`

Suggested SQL (review before running — nothing was changed automatically):

```sql
SELECT * FROM transactions WHERE amount IS NULL OR amount <= 0
ORDER BY amount DESC;  -- review extremes manually; never auto-delete money rows
```

Suggested pandas:

```python
amounts = pd.to_numeric(df['amount'], errors='coerce')
```

### 13. [LOW] Inconsistent casing/spacing in 'currency'

- **What:** The same 'currency' value appears with different casing/spelling, affecting 60 rows (3.4%).
- **Business impact:** One real category is split into several in reports and filters.
- **Examples:** `[[' USD', 'USD', 'Usd', 'usd'], ['EUR', 'eur']]`

Suggested SQL (review before running — nothing was changed automatically):

```sql
UPDATE transactions SET currency = LOWER(TRIM(currency));
-- then map remaining unexpected values to the canonical list
```

Suggested pandas:

```python
df['currency'] = df['currency'].astype(str).str.strip().str.lower()
```

### 14. [LOW] Inconsistent casing/spacing in 'status'

- **What:** The same 'status' value appears with different casing/spelling, affecting 40 rows (2.3%).
- **Business impact:** One real category is split into several in reports and filters.
- **Examples:** `[[' completed', 'COMPLETED', 'Completed', 'completed']]`

Suggested SQL (review before running — nothing was changed automatically):

```sql
UPDATE transactions SET status = LOWER(TRIM(status));
-- then map remaining unexpected values to the canonical list
```

Suggested pandas:

```python
df['status'] = df['status'].astype(str).str.strip().str.lower()
```

### 15. [LOW] Near-duplicate category values in 'merchant_category'

- **What:** The same 'merchant_category' value appears with different casing/spelling, affecting 18 rows (1.0%).
- **Business impact:** One real category is split into several in reports and filters.
- **Examples:** `[['Dining ', 'dining'], ['GROCERIES', 'Groceries', 'groceries']]`

Suggested SQL (review before running — nothing was changed automatically):

```sql
UPDATE transactions SET merchant_category = LOWER(TRIM(merchant_category));
-- then map remaining unexpected values to the canonical list
```

Suggested pandas:

```python
df['merchant_category'] = df['merchant_category'].astype(str).str.strip().str.lower()
```

## Safe-fix preview (dry-run on a copy, source untouched)

- Duplicate rows that would be removed: 25
- Category values that would be normalised: 79
- Rows after preview: 1,734

## Recommendations

1. Fix critical/high issues at the source system, not only downstream.
2. Quarantine invalid rows instead of silently dropping or inventing values.
3. Add validation at ingestion (types, allowed values, uniqueness, referential checks).
4. Re-run this agent after fixes and track the quality score over time.

_Generated by the Data Quality AI Agent. Synthetic/sample data only unless you point it at your own files._
