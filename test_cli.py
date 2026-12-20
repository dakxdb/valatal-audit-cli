"""Black-box checks for the two public commands on synthetic inputs."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parent


def audit(*args):
    return json.loads(subprocess.check_output(
        [sys.executable, "valatal_audit_cli.py", *args], cwd=ROOT, text=True
    ))


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.payables = audit("payables", "samples/payables_3way_mismatch.csv")

    def test_notice_window(self):
        data = audit("contracts", "samples/contracts_trap.csv", "--as-of", "2026-12-19")
        self.assertEqual(data["flagged_count"], 3)
        self.assertEqual([row["days_remaining"] for row in data["findings"]], [9, None, -9])

    def test_matching_row_excluded(self):
        self.assertEqual([row["invoice_id"] for row in self.payables["exceptions"]],
                         ["INV-4092", "INV-7811", "INV-4092"])

    def test_missing_receipt(self):
        self.assertIn("missing_goods_receipt", self.payables["exceptions"][1]["flags"])

    def test_duplicate_invoice(self):
        self.assertIn("duplicate_invoice", self.payables["exceptions"][2]["flags"])

    def test_row_exposure(self):
        self.assertEqual(self.payables["total_exposure_usd"], 682500)
        self.assertEqual(self.payables["exceptions"][0]["exposure_usd"], 35000)
