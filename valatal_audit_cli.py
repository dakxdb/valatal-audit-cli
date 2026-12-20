#!/usr/bin/env python3
"""Valatal Zero-Dependency Contract Notice & 3-Way Payables Audit CLI.

Runs completely offline using Python 3 stdlib (csv, decimal, datetime, argparse, json)
so operators can audit vendor renewal notice traps and PO/receipt/invoice mismatches
before uploading anything or starting a 14-day diagnostic.
"""

from __future__ import annotations

import argparse
import csv
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
from typing import Any


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dec(val: Any) -> Decimal:
    cleaned = str(val or "0").replace("$", "").replace(",", "").strip() or "0"
    return Decimal(cleaned).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def audit_contracts_csv(path: Path, as_of: date, warning_days: int = 45) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    total_annual = Decimal("0.00")
    at_risk_annual = Decimal("0.00")

    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        for row_num, row in enumerate(csv.DictReader(fh), start=2):
            norm = {k.strip().lower().replace(" ", "_"): (v or "").strip() for k, v in row.items() if k}
            vendor = norm.get("vendor") or norm.get("vendor_name") or f"Row {row_num}"
            annual = _dec(norm.get("annual_spend") or norm.get("annual_cost") or 0)
            total_annual += annual
            notice_raw = norm.get("notice_deadline") or norm.get("notice_date") or ""
            auto_renew = norm.get("auto_renew", "").lower() in {"true", "yes", "1", "evergreen"}
            days_left: int | None = None
            if notice_raw:
                try:
                    days_left = (date.fromisoformat(notice_raw[:10]) - as_of).days
                except ValueError:
                    days_left = None

            if (days_left is not None and days_left <= warning_days) or (auto_renew and days_left is None):
                at_risk_annual += annual
                findings.append({
                    "row": row_num,
                    "vendor": vendor,
                    "annual_spend_usd": float(annual),
                    "notice_deadline": notice_raw or "UNSPECIFIED",
                    "days_remaining": days_left,
                    "auto_renew": auto_renew,
                    "severity": "CRITICAL" if (days_left is not None and days_left <= 15) else "HIGH",
                    "action": "Send written non-renewal / renegotiation notice before deadline lock.",
                })

    return {
        "file": str(path),
        "basis_sha256": _file_sha256(path),
        "as_of": as_of.isoformat(),
        "total_annual_spend_usd": float(total_annual),
        "at_risk_annual_spend_usd": float(at_risk_annual),
        "flagged_count": len(findings),
        "findings": findings,
    }


def audit_payables_3way_csv(path: Path) -> dict[str, Any]:
    seen_invoices: set[tuple[str, str, Decimal]] = set()
    exceptions: list[dict[str, Any]] = []
    total_flagged_usd = Decimal("0.00")

    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        for row_num, row in enumerate(csv.DictReader(fh), start=2):
            norm = {k.strip().lower().replace(" ", "_"): (v or "").strip() for k, v in row.items() if k}
            inv_id = norm.get("invoice_id") or f"INV-{row_num}"
            vendor = norm.get("vendor") or norm.get("vendor_name") or "Unknown"
            po_amt = _dec(norm.get("po_amount") or 0)
            rcpt_amt = _dec(norm.get("receipt_amount") or norm.get("received_amount") or 0)
            inv_amt = _dec(norm.get("invoice_amount") or 0)
            key = (vendor.lower(), inv_id.lower(), inv_amt)

            reasons: list[str] = []
            if key in seen_invoices:
                reasons.append("duplicate_invoice")
            seen_invoices.add(key)

            if rcpt_amt == Decimal("0.00") and inv_amt > Decimal("0.00"):
                reasons.append("missing_goods_receipt")
            if inv_amt > po_amt > Decimal("0.00"):
                reasons.append(f"invoice_exceeds_po_by_${inv_amt - po_amt:,.2f}")
            if inv_amt > rcpt_amt > Decimal("0.00"):
                reasons.append(f"overbilled_vs_receipt_by_${inv_amt - rcpt_amt:,.2f}")

            if reasons:
                delta = max(Decimal("0.00"), inv_amt - min(po_amt, rcpt_amt)) if po_amt > 0 else inv_amt
                total_flagged_usd += delta
                exceptions.append({
                    "row": row_num,
                    "invoice_id": inv_id,
                    "vendor": vendor,
                    "po_amount_usd": float(po_amt),
                    "receipt_amount_usd": float(rcpt_amt),
                    "invoice_amount_usd": float(inv_amt),
                    "flags": reasons,
                    "exposure_usd": float(delta),
                })

    return {
        "file": str(path),
        "basis_sha256": _file_sha256(path),
        "flagged_count": len(exceptions),
        "total_exposure_usd": float(total_flagged_usd),
        "exceptions": exceptions,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Valatal Offline Contract & 3-Way Payables Audit CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    c_cmd = sub.add_parser("contracts", help="Audit vendor contract CSV for notice & auto-renewal traps.")
    c_cmd.add_argument("csv_path", type=Path)
    c_cmd.add_argument("--as-of", default=date.today().isoformat())
    c_cmd.add_argument("--warning-days", type=int, default=45)

    p_cmd = sub.add_parser("payables", help="Audit PO / Receipt / Invoice CSV for 3-way match leakage.")
    p_cmd.add_argument("csv_path", type=Path)

    args = parser.parse_args(argv)
    if args.cmd == "contracts":
        out = audit_contracts_csv(args.csv_path, date.fromisoformat(args.as_of), warning_days=args.warning_days)
    else:
        out = audit_payables_3way_csv(args.csv_path)

    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
