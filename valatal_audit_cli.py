#!/usr/bin/env python3
"""Valatal Zero-Dependency Contract Notice & 3-Way Payables Audit CLI.

Runs completely offline using Python 3 stdlib (csv, decimal, datetime, argparse, json)
so operators can audit vendor renewal notice traps and PO/receipt/invoice mismatches
before uploading anything or starting a 14-day diagnostic.
"""

from __future__ import annotations

import argparse
import csv
import re
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
from typing import Any


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dec(val: Any) -> Decimal:
    text = str(val).strip()
    if not re.fullmatch(r"\$?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{1,2})?", text):
        raise ValueError("Expected a nonnegative USD amount with at most two decimal places")
    amount = Decimal(text.replace("$", "").replace(",", ""))
    if amount > Decimal("999999999999.99"):
        raise ValueError("Amount outside supported range")
    return amount.quantize(Decimal("0.01"))


def _records(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh, strict=True)
        fields = [f.strip().lower().replace(" ", "_") for f in reader.fieldnames or []]
        if not fields or "" in fields or len(set(fields)) != len(fields):
            raise ValueError("Provide distinct nonempty headers")
        reader.fieldnames = fields
        for row in reader:
            if None in row:
                raise ValueError(f"Extra columns on line {reader.line_num}")
            yield reader.line_num, {k: (v or "").strip() for k, v in row.items()}


def audit_contracts_csv(path: Path, as_of: date, warning_days: int = 45) -> dict[str, Any]:
    if warning_days < 0:
        raise ValueError("Expected nonnegative warning days")
    row_num = 0
    findings: list[dict[str, Any]] = []
    total_annual = Decimal("0.00")
    at_risk_annual = Decimal("0.00")

    for row_num, norm in _records(path):
        if not (norm.get("vendor") or norm.get("vendor_name")):
            raise ValueError(f"Missing vendor on line {row_num}")
        if norm.get("auto_renew", "").lower() not in {"true", "yes", "1", "evergreen", "false", "no", "0"}:
            raise ValueError(f"Missing or invalid renewal status on line {row_num}")
        vendor = norm.get("vendor") or norm.get("vendor_name") or f"Row {row_num}"
        annual = _dec(norm.get("annual_spend") or norm.get("annual_cost") or "")
        total_annual += annual
        notice_raw = norm.get("notice_deadline") or norm.get("notice_date") or ""
        auto_renew = norm.get("auto_renew", "").lower() in {"true", "yes", "1", "evergreen"}
        days_left: int | None = None
        if notice_raw:
            try:
                days_left = (date.fromisoformat(notice_raw) - as_of).days
            except ValueError:
                raise ValueError(f"Invalid notice date on line {row_num}")

        if (days_left is not None and days_left <= warning_days) or (auto_renew and days_left is None):
            at_risk_annual += annual
            findings.append({
                "row": row_num,
                "vendor": vendor,
                "annual_spend_usd": format(annual, ".2f"),
                "notice_deadline": notice_raw or "UNSPECIFIED",
                "days_remaining": days_left,
                "auto_renew": auto_renew,
                "severity": "CRITICAL" if (days_left is not None and days_left <= 15) else "HIGH",
                "action": "Review signed terms, notice timing and available options.",
            })

    if not row_num:
        raise ValueError("No contract records")
    return {
        "file": str(path),
        "basis_sha256": _file_sha256(path),
        "as_of": as_of.isoformat(),
        "total_annual_spend_usd": format(total_annual, ".2f"),
        "at_risk_annual_spend_usd": format(at_risk_annual, ".2f"),
        "flagged_count": len(findings),
        "findings": findings,
    }


def audit_payables_3way_csv(path: Path) -> dict[str, Any]:
    seen: dict[tuple[str, str], set[Decimal]] = {}
    counts: Counter[str] = Counter()
    exceptions = []
    total = Decimal("0")
    for number, row in _records(path):
        vendor = row.get("vendor") or row.get("vendor_name", "")
        invoice = row.get("invoice_id", "")
        flags = []
        if not vendor:
            flags.append("missing_vendor")
        if not invoice:
            flags.append("missing_invoice_id")
        amounts = {}
        for field in ("po_amount", "receipt_amount", "invoice_amount"):
            value = row.get(field, "")
            if field == "receipt_amount" and not value:
                value = row.get("received_amount", "")
            if not value:
                flags.append("missing_" + field)
                continue
            try:
                amounts[field] = _dec(value)
            except (ValueError, InvalidOperation):
                flags.append("invalid_" + field)

        invalid = any(f.startswith("invalid_") for f in flags)
        missing = bool(flags)
        billed = amounts.get("invoice_amount")
        if vendor and invoice and billed is not None:
            prior = seen.setdefault((vendor.casefold(), invoice.casefold()), set())
            if billed in prior:
                flags.append("duplicate_invoice")
            if prior - {billed}:
                flags.append("invoice_amount_changed")
            prior.add(billed)

        waiver = row.get("waiver_reference", "")
        if waiver:
            flags.append("waiver_requires_review")
        exposure = None
        if not missing:
            po, received = amounts["po_amount"], amounts["receipt_amount"]
            if received == 0 and billed > 0:
                flags.append("missing_goods_receipt")
            if billed > po:
                flags.append(f"invoice_exceeds_po_by_${billed - po:,.2f}")
            if billed > received > 0:
                flags.append(f"overbilled_vs_receipt_by_${billed - received:,.2f}")
            exposure = max(Decimal("0"), billed - min(po, received))
            total += exposure

        status = ("invalid_input" if invalid else "missing_evidence" if missing else
                  "waiver_review" if waiver else "discrepancy" if flags else "matched")
        counts[status] += 1
        if flags:
            exceptions.append({
                "row": number, "invoice_id": invoice, "vendor": vendor, "status": status,
                "flags": flags, "waiver_reference": waiver or None,
                **{key + "_usd": format(value, ".2f") for key, value in amounts.items()},
                "exposure_usd": format(exposure, ".2f") if exposure is not None else None,
            })
    if not counts:
        raise ValueError("No invoice records")
    return {
        "file": str(path), "basis_sha256": _file_sha256(path),
        "flagged_count": len(exceptions), "status_counts": dict(counts),
        "total_exposure_usd": format(total, ".2f"),
        "scope": "Gross flagged row exposure includes repeat and disputed rows. Incomplete rows are unpriced. No payment or waiver is authorized.",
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
    try:
        if args.cmd == "contracts":
            out = audit_contracts_csv(args.csv_path, date.fromisoformat(args.as_of), warning_days=args.warning_days)
        else:
            out = audit_payables_3way_csv(args.csv_path)
    except (ValueError, OSError, InvalidOperation, csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
