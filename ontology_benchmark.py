"""Run with Python 3.10+ and DuckDB. Synthetic inputs only. No network or credentials."""
import json
import duckdb

# These are the queries used by the Valatal governed metric catalog.
GOVERNED = {
    "CAP_PRICED_BACKLOG_M": "SELECT ROUND(COALESCE(SUM(stated_cost), 0) / 1000000.0, 2) FROM projects WHERE has_numeric_cost",
    "CAP_QUOTE_COMPLETENESS_PCT": "SELECT ROUND(COALESCE(AVG(CASE WHEN has_numeric_cost THEN 100.0 ELSE 0.0 END), 0), 1) FROM projects",
    "CAP_MANDATORY_SHARE_PCT": "SELECT ROUND(COALESCE(AVG(CASE WHEN is_mandatory THEN 100.0 ELSE 0.0 END), 0), 1) FROM projects",
    "CAP_RUBRIC_AVG_27": "SELECT ROUND(COALESCE(AVG(rubric_score), 0), 1) FROM projects",
    "PROC_RECOVERABLE_SPEND_USD": "SELECT ROUND(COALESCE(SUM(recoverable_amount), 0), 2) FROM vendor_contracts",
    "ACAD_LOW_FILL_ADJUNCT_USD": "SELECT ROUND(COALESCE(SUM(avoidable_cost), 0), 2) FROM course_sections WHERE enrolled_count < 10",
}

# Direct queries against the same tables. No metric registry or injected errors.
DIRECT = {
    "CAP_PRICED_BACKLOG_M": "SELECT coalesce(round(sum(if(has_numeric_cost, stated_cost, 0))/1e6,2),0) FROM projects",
    "CAP_QUOTE_COMPLETENESS_PCT": "SELECT coalesce(round(100.0*countif(has_numeric_cost)/nullif(count(*),0),1),0) FROM projects",
    "CAP_MANDATORY_SHARE_PCT": "SELECT coalesce(round(100.0*countif(is_mandatory)/nullif(count(*),0),1),0) FROM projects",
    "CAP_RUBRIC_AVG_27": "SELECT coalesce(round(sum(rubric_score)/nullif(count(rubric_score),0),1),0) FROM projects",
    "PROC_RECOVERABLE_SPEND_USD": "SELECT coalesce(round(sum(coalesce(recoverable_amount,0)),2),0) FROM vendor_contracts",
    "ACAD_LOW_FILL_ADJUNCT_USD": "SELECT coalesce(round(sum(if(enrolled_count < 10, avoidable_cost, 0)),2),0) FROM course_sections",
}

# Each fixture contains projects, contracts, sections and a hand-calculated answer key.
FIXTURES = {
    "Mixed portfolio": (
        [(1_000_000, True, True, 18), (2_500_000, True, False, 24),
         (None, False, True, None), (None, False, False, 12)],
        [(950_000, 4000), (200_000, 1500)],
        [(9, 4500), (10, 6000), (11, 9000)],
        [3.5, 50, 50, 18, 5500, 4500],
    ),
    "Credits and missing values": (
        [(0, True, False, None), (None, False, True, 27), (600_000, True, False, 21)],
        [(2000, 501.25), (4000, -100), (7000, None)],
        [(0, 10.25), (9, 20), (10, 999), (2, None)],
        [0.6, 66.7, 33.3, 24, 401.25, 30.25],
    ),
    "Empty tables": ([], [], [], [0, 0, 0, 0, 0, 0]),
}
SCHEMAS = {
    "projects": "stated_cost DOUBLE, has_numeric_cost BOOLEAN, is_mandatory BOOLEAN, rubric_score DOUBLE",
    "vendor_contracts": "annual_spend DOUBLE, recoverable_amount DOUBLE",
    "course_sections": "enrolled_count INTEGER, avoidable_cost DOUBLE",
}
KEYS = ("CAP_PRICED_BACKLOG_M", "CAP_QUOTE_COMPLETENESS_PCT", "CAP_MANDATORY_SHARE_PCT",
        "CAP_RUBRIC_AVG_27", "PROC_RECOVERABLE_SPEND_USD", "ACAD_LOW_FILL_ADJUNCT_USD")


def run():
    cases = []
    for fixture, (*tables, answers) in FIXTURES.items():
        with duckdb.connect(":memory:") as db:
            for (name, schema), rows in zip(SCHEMAS.items(), tables, strict=True):
                db.execute(f"CREATE TABLE {name} ({schema})")
                if rows:
                    placeholders = ",".join("?" for _ in rows[0])
                    db.executemany(f"INSERT INTO {name} VALUES ({placeholders})", rows)
            for key, expected in zip(KEYS, answers, strict=True):
                record = dict(case_id=f"SQL-{len(cases)+1:02d}", question=fixture,
                              metric_or_task=key, expected=expected)
                for mode, queries in (("ontology", GOVERNED), ("raw_unlinked", DIRECT)):
                    sql = queries[key]
                    result = db.execute(sql).fetchall()
                    record[mode + "_sql"] = sql
                    record[mode + "_value"] = result[0][0] if result else None
                    record[mode + "_passed"] = result == [(expected,)]
                cases.append(record)

    def score(mode):
        passed = sum(c[mode + "_passed"] for c in cases)
        return dict(passed=passed, total=len(cases), accuracy_pct=round(100*passed/len(cases), 2))

    governed, direct = score("ontology"), score("raw_unlinked")
    return dict(benchmark_suite="Valatal SQL parity v1", engine=duckdb.__version__,
                methodology="Exact scalar equality against hand-calculated synthetic answers.",
                task_count=len(cases), ontology_mode=governed, raw_unlinked_mode=direct,
                accuracy_lift_pts=round(governed["accuracy_pct"]-direct["accuracy_pct"], 2), cases=cases)


if __name__ == "__main__":
    report = run()
    print(json.dumps(report, indent=2))
    if any(report[m]["passed"] != report["task_count"] for m in ("ontology_mode", "raw_unlinked_mode")):
        raise SystemExit(1)
