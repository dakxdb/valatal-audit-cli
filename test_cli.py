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

        for row in [data, *data["findings"]]:
            for key, value in row.items():
                if key.endswith("_usd"):
                    self.assertRegex(value, r"^\d+\.\d{2}$")

    def test_memo_examples(self):
        for name, amount in [("original.csv", "35000.00"), ("revised.csv", "0.00")]:
            self.assertEqual(audit("payables", name)["total_exposure_usd"], amount)

    def test_matching_row_excluded(self):
        self.assertEqual([row["invoice_id"] for row in self.payables["exceptions"]],
                         ["INV-4092", "INV-7811", "INV-4092"])

    def test_missing_receipt(self):
        self.assertIn("missing_goods_receipt", self.payables["exceptions"][1]["flags"])

    def test_duplicate_invoice(self):
        self.assertIn("duplicate_invoice", self.payables["exceptions"][2]["flags"])

    def test_row_exposure(self):
        self.assertEqual(self.payables["total_exposure_usd"], "682500.00")
        self.assertEqual(self.payables["exceptions"][0]["exposure_usd"], "35000.00")


class EvidenceTest(unittest.TestCase):
    def run_csv(self, data, command="payables"):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.csv"
            path.write_text(data, encoding="utf-8")
            return subprocess.run([sys.executable, "valatal_audit_cli.py", command, path],
                                  cwd=ROOT, capture_output=True, text=True)

    def check_rows(self, rows):
        proc = self.run_csv("invoice_id,vendor,invoice_amount,receipt_amount,po_amount,waiver_reference\n" + rows)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_missing_invalid_zero_and_waiver(self):
        data = self.check_rows("X,A,100,100,,\nY,A,100,100,NaN,\nZ,A,100,100,0,\nW,A,100,100,100,W1")
        self.assertEqual(data["status_counts"], dict(missing_evidence=1, invalid_input=1, discrepancy=1, waiver_review=1))
        self.assertEqual([r["exposure_usd"] for r in data["exceptions"]], [None, None, "100.00", "0.00"])
        self.assertIn("missing_po_amount", data["exceptions"][0]["flags"])

    def test_fractional_dollars(self):
        data = self.check_rows("X,A,999999999999.99,0.01,0.02,")
        row = data["exceptions"][0]
        self.assertEqual(row["invoice_amount_usd"], "999999999999.99")
        self.assertEqual(row["receipt_amount_usd"], "0.01")
        self.assertEqual(row["po_amount_usd"], "0.02")
        self.assertEqual(row["exposure_usd"], "999999999999.98")
        self.assertEqual(data["total_exposure_usd"], "999999999999.98")

    def test_changed_invoice(self):
        data = self.check_rows("X,A,100,100,100,\nx,a,101,101,101,\nX,B,101,101,101,")
        self.assertEqual(data["status_counts"]["matched"], 2)
        self.assertEqual(data["exceptions"][0]["flags"], ["invoice_amount_changed"])

    def test_unpriced_inputs(self):
        for val in ("Infinity", "-1", "0.005", "1e2", "USD1"):
            self.assertEqual(self.check_rows(f"X,A,{val},100,100,")["status_counts"], {"invalid_input": 1})

    def test_bad_files(self):
        for text in ("", "vendor,Vendor\nA,A", "vendor\nA,extra", "vendor\n"):
            self.assertEqual(self.run_csv(text).returncode, 2)
        for row in ("A,100,yes,2026-13-01", "A,,yes,", "A,100,unknown,"):
            result = self.run_csv("vendor,annual_spend,auto_renew,notice_deadline\n" + row, "contracts")
            self.assertEqual(result.returncode, 2)
