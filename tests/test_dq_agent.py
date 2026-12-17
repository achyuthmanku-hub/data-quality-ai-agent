"""Self-checks: run with `python -m unittest discover -s tests -v`."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pandas as pd  # noqa: E402

from dq_agent.pipeline import run_pipeline  # noqa: E402
from generate_sample_data import build  # noqa: E402


class TestSampleDataDetection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.transactions, cls.customers = build()
        cls.report, cls.preview = run_pipeline(
            cls.transactions, dataset_name="sample", reference=cls.customers)
        cls.by_type = {}
        for issue in cls.report.issues:
            cls.by_type.setdefault(issue.issue_type, []).append(issue)

    def test_planted_issue_types_are_detected(self):
        for expected in ("duplicate_rows", "duplicate_ids", "missing_values",
                         "invalid_email", "invalid_date", "future_date",
                         "non_positive_amount", "amount_outliers",
                         "invalid_category", "inconsistent_category_format",
                         "referential_integrity", "volume_anomaly"):
            self.assertIn(expected, self.by_type, f"missing detector result: {expected}")

    def test_exact_duplicate_count(self):
        dupes = self.by_type["duplicate_rows"][0]
        self.assertEqual(dupes.affected_rows, 25)

    def test_orphan_customer_count(self):
        orphans = self.by_type["referential_integrity"][0]
        self.assertEqual(orphans.affected_rows, 20)

    def test_every_issue_is_explained_with_a_fix(self):
        for issue in self.report.issues:
            self.assertTrue(issue.explanation)
            self.assertTrue(issue.business_impact)
            self.assertTrue(issue.suggested_sql)
            self.assertTrue(issue.suggested_pandas)

    def test_score_is_below_perfect_and_mode_is_deterministic(self):
        self.assertLess(self.report.quality_score, 100)
        self.assertGreater(self.report.quality_score, 0)
        self.assertEqual(self.report.mode, "deterministic")

    def test_preview_does_not_mutate_source(self):
        before = len(self.transactions)
        self.assertEqual(self.preview["duplicate_rows_removed"], 25)
        self.assertEqual(len(self.transactions), before)


class TestCleanData(unittest.TestCase):
    def test_clean_frame_scores_high(self):
        df = pd.DataFrame({
            "transaction_id": [f"TXN-{i}" for i in range(100)],
            "customer_email": [f"user{i}@example.com" for i in range(100)],
            "amount": [10.0 + i for i in range(100)],
            "status": ["completed"] * 100,
        })
        report, _ = run_pipeline(df, dataset_name="clean")
        self.assertEqual(report.issues, [])
        self.assertEqual(report.quality_score, 100.0)


if __name__ == "__main__":
    unittest.main()
