"""Dashboard checks: the web code path must agree with the CLI numbers.

Skipped automatically when the dashboard dependencies are not installed,
so the CLI-only test run stays dependency-light.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    import dashboard
    from fastapi.testclient import TestClient
except Exception:  # dashboard extras (or httpx, for TestClient) not installed
    dashboard = None


@unittest.skipUnless(dashboard, "dashboard dependencies not installed")
class TestDashboardAnalysisPath(unittest.TestCase):
    def test_sample_data_scores_79_8_with_15_issues(self):
        transactions, customers = dashboard._load_sample()
        result = dashboard.analyze_dataframe(
            transactions, "sample_transactions.csv", reference=customers)
        self.assertEqual(result["total_rows"], 1759)
        self.assertEqual(result["quality_score"], 79.8)
        self.assertEqual(result["issues_found"], 15)
        self.assertEqual(result["issues_by_severity"]["high"], 8)
        self.assertEqual(result["preview"]["duplicate_rows_removed"], 25)
        self.assertIn("79.8", result["markdown_report"])

    def test_health_and_sample_endpoints(self):
        client = TestClient(dashboard.app)
        self.assertEqual(client.get("/api/health").json(), {"status": "ok"})
        self.assertIn("Data Quality AI Agent", client.get("/").text)
        payload = client.get("/api/sample").json()
        self.assertEqual(payload["quality_score"], 79.8)
        self.assertEqual(payload["issues_found"], 15)

    def test_upload_endpoint(self):
        client = TestClient(dashboard.app)
        csv = b"transaction_id,customer_email,amount\nTXN-1,not-an-email,10\nTXN-1,,10\n"
        payload = client.post(
            "/api/analyze",
            files={"file": ("tiny.csv", csv, "text/csv")}).json()
        self.assertEqual(payload["dataset_name"], "tiny.csv")
        self.assertEqual(payload["total_rows"], 2)
        self.assertGreater(payload["issues_found"], 0)


if __name__ == "__main__":
    unittest.main()
