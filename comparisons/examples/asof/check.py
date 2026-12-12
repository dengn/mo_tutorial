"""Run the read-only local fixtures for DuckDB and the selected SQL clients."""
import argparse
from getpass import getpass
import os
from pathlib import Path
import subprocess

import duckdb


def postgres(sql):
    # Connection parameters come from the user's standard libpq settings.
    text = subprocess.check_output(
        ["psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1"], input=sql, text=True
    )
    for row in text.splitlines():
        reading, gain = row.split("|")
        yield int(reading), int(gain) if gain else None


def verify(engine, run):
    original = Path(__file__).with_name(engine + ".sql").read_text()
    for cutoff, gains in [(22, [None, 100, 100, 110, 200, None, 100]),
                          (40, [None, 105, 105, 110, 200, None, 105])]:
        sql = original.replace("known_s <= 40", f"known_s <= {cutoff}")
        observed = list(run(sql))
        expected = list(enumerate(gains, start=101))
        if observed != expected:
            raise AssertionError(f"{engine} cutoff {cutoff}: expected {expected}, saw {observed}")
        print(f"PASS {engine} cutoff {cutoff}: {observed}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--postgres", action="store_true", help="also run psql using libpq settings")
    parser.add_argument("--mo", action="store_true", help="also run on local MatrixOne")
    args = parser.parse_args()
    with duckdb.connect() as db:
        verify("duckdb", lambda sql: db.execute(sql).fetchall())
    if args.postgres:
        verify("postgres", postgres)
    if args.mo:
        import pymysql

        with pymysql.connect(host="127.0.0.1", port=int(os.getenv("MO_PORT", "6001")),
                             user=os.environ["MO_USER"], read_timeout=30, autocommit=True,
                             password=os.getenv("MO_PASSWORD") or getpass("Local MatrixOne password: ")) as conn:
            with conn.cursor() as cur:
                def query(sql):
                    cur.execute(sql)
                    return cur.fetchall()

                verify("matrixone", query)


if __name__ == "__main__":
    main()
