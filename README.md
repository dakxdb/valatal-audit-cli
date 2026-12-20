# Valatal audit CLI

Check renewal deadlines and match invoices to purchase orders and receipts locally. Python 3.10+ is enough for the audit CLI. No account, uploads or pip dependencies.

## Try the synthetic ledger

From this directory, run either command.

```sh
python3 valatal_audit_cli.py payables samples/payables_3way_mismatch.csv
python3 valatal_audit_cli.py contracts samples/contracts_trap.csv --as-of 2026-12-19 --warning-days 45
```

The first command flags three rows. INV-4092 is $35,000 over its purchase order and appears twice. INV-7811 has no goods receipt. INV-9104 matches. The $682,500 total adds flagged row exposures, including duplicate rows. Review each exception before estimating any recoverable amount.

The second command uses a fixed reference date. The sample includes an upcoming notice, an unspecified evergreen deadline and a missed notice. Check signed terms before acting.

For your own exports, match the headers in [samples](samples/). Use decimal amounts without currency symbols and ISO dates. Output includes the input file digest. Keep reports containing private information local.

## Interpret an exception

Payables require vendor, invoice ID and nonnegative USD amounts for the invoice, purchase order and receipt. Use up to two decimal places. Blank fields produce `missing_evidence`, malformed amounts produce `invalid_input`, and either makes exposure unknown. Explicit zero is a recorded amount. An optional `waiver_reference` requires human review. A repeat vendor and invoice ID triggers a repeat or changed-amount flag, ignoring case. Gross exposure is the positive difference between the invoice and the smaller of PO and receipt. A match never authorizes payment.

The [browser screen](https://valatal.com/capabilities) checks tabular costs, duplicate keys and numeric days to notice through day 60. The offline contracts command uses dates and a 45-day default. The payables command performs the three-way check.

## Run the CLI tests

```text
$ python3 -B -m unittest -v
test_duplicate_invoice (test_cli.AuditTest.test_duplicate_invoice) ... ok
test_matching_row_excluded (test_cli.AuditTest.test_matching_row_excluded) ... ok
test_missing_receipt (test_cli.AuditTest.test_missing_receipt) ... ok
test_notice_window (test_cli.AuditTest.test_notice_window) ... ok
test_row_exposure (test_cli.AuditTest.test_row_exposure) ... ok
test_bad_files (test_cli.EvidenceTest.test_bad_files) ... ok
test_changed_invoice (test_cli.EvidenceTest.test_changed_invoice) ... ok
test_missing_invalid_zero_and_waiver (test_cli.EvidenceTest.test_missing_invalid_zero_and_waiver) ... ok
test_unpriced_inputs (test_cli.EvidenceTest.test_unpriced_inputs) ... ok

----------------------------------------------------------------------
Ran 9 tests in 1.038s

OK
```

[Browser sandbox](https://valatal.com/demo) · [MIT license](LICENSE)

## Reproduce the SQL benchmark

This separate experiment uses DuckDB. The [runner](ontology_benchmark.py) includes the six production metric queries, direct SQL alternatives, synthetic rows and answer keys. Run in a fresh virtual environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install duckdb==2.0.1
.venv/bin/python ontology_benchmark.py > report.json
diff -u benchmark.json report.json
```

The runner creates a new in-memory database for each of three fixtures. Each query must return exactly one row and one column equal to the hand-calculated value, including the stated rounding. A mismatch exits nonzero. The reference run scored **18/18 in each arm**. Both implementations use the same data and task definitions. The direct baseline is written by hand and can tie or beat the governed queries.

For example, the mixed portfolio has two priced projects worth $3.5M together, two mandatory projects out of four, and three nonmissing scores averaging 18. The two contracts offer $5,500 combined recovery. Only the section below ten students contributes $4,500. The other fixtures cover credits, missing costs, a zero price, boundary enrollment and empty tables.

Try changing one query to return 999 and run again to observe the failing cases. For new fixtures, compute expected values independently in KEYS order. This small, open correctness suite cannot establish language-model performance, a cost advantage, or accuracy on customer data.

## Check a different layout and an incorrect transformation

Run `.venv/bin/python check_layout.py` with DuckDB installed. A separate synthetic intake stores prices in cents with reordered columns. The quoted projects total $2.75M. Skipping conversion makes both queries return $275M. Agreement alone misses that error, while the independent answer catches it. This control sits outside the 18 scored cases.
