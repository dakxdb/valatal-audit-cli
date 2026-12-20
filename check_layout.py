"""An additional SQL control, kept outside the published 18 cases."""
import duckdb
from ontology_benchmark import DIRECT, GOVERNED


def check():
    with duckdb.connect(":memory:") as db:
        db.execute("CREATE TABLE intake (quoted BOOLEAN, reference VARCHAR, price_cents BIGINT)")
        db.execute("INSERT INTO intake VALUES (true, 'B', 225000000), (false, 'C', 700000000), (true, 'A', 50000000)")
        for divisor in (100, 1):
            db.execute(f"""CREATE OR REPLACE VIEW projects AS
                SELECT quoted AS has_numeric_cost, reference, price_cents / {divisor} AS stated_cost FROM intake""")
            for name, queries in (("catalog", GOVERNED), ("direct", DIRECT)):
                actual = db.execute(queries["CAP_PRICED_BACKLOG_M"]).fetchall()
                expected = [(2.75,)] if divisor == 100 else [(275.0,)]
                if actual != expected:
                    raise ValueError(f"{name} returned {actual}, expected {expected}")
                print(name, actual, "correct" if divisor == 100 else "wrong units detected by answer key")


if __name__ == "__main__":
    check()
