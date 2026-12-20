# Valatal Offline Audit CLI (`valatal_audit_cli.py`)

Zero-dependency Python 3 stdlib command-line auditor for vendor renewal notice traps, auto-renewing evergreen schedules, duplicate invoices, and 3-way PO / goods-receipt / invoice mismatches.

Runs **100% offline** with **zero external packages**, **zero API keys**, and **zero network egress**, pinning every run to the exact SHA-256 digest (`basis_sha256`) of the input CSV.

---

## 15-Second Quickstart (3 Commands)

```bash
# 1. Verify contract renewal & evergreen notice traps on the sample dataset
python3 valatal_audit_cli.py contracts samples/contracts_trap.csv --as-of 2026-12-19 --warning-days 45

# 2. Detect altered vendor rates, missing receipts, and duplicate invoices on the 3-way payables ledger
python3 valatal_audit_cli.py payables samples/payables_3way_mismatch.csv

# 3. Point either command at your own ERP/procurement CSV exports offline
python3 valatal_audit_cli.py payables /path/to/your_ap_export.csv
```

## What the Sample Trap Dataset Demonstrates

- **`samples/contracts_trap.csv`:**
  - `Northstar Ledger Systems` ($612,500/yr): renewal notice deadline `2026-12-28` (`auto_renew=true`) falls inside the 45-day lock window (`CRITICAL`).
  - `Harbor Facility Services` ($185,000/yr): evergreen auto-renew with blank notice deadline (`HIGH`).
  - `Apex Mechanical Corp.` ($385,000/yr): missed deadline (`2026-12-10`) flagged as overdue (`CRITICAL`).
- **`samples/payables_3way_mismatch.csv`:**
  - `INV-4092` (`Apex Mechanical Corp.`): Invoice `$420,000.00` exceeds `$385,000.00` PO and receiving ticket (`+$35,000.00` variance) and appears twice (`duplicate_invoice`).
  - `INV-7811` (`Northstar Ledger Systems`): Invoice `$612,500.00` with `$0.00` goods receipt (`missing_goods_receipt` + `invoice_exceeds_po_by_$47,500.00`).
  - `INV-9104` (`Harbor Facility Services`): Exact `$142,000.00` 3-way match passes clean.

## Live Sandbox & Full Workspace

- Test the browser-based SHA-256 tamper invalidation lab, constrained capital solver, and 3D spatial twin at [valatal.com/demo](https://valatal.com/demo).
- For production ERP/VDR deployment across portfolio entities, apply via [valatal.com/contact](https://valatal.com/contact).

## License

MIT License — copyright (c) 2026 Valatal.
