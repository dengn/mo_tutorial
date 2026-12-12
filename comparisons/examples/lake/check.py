"""Compare physical files, lake table versions and optional local MatrixOne reads."""
import argparse
from contextlib import ExitStack
from getpass import getpass
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from uuid import uuid4

from deltalake import DeltaTable, write_deltalake
import duckdb
import pyarrow as pa
import pyarrow.csv as csv
import pyarrow.parquet as pq
from pyiceberg.catalog import load_catalog
from pyiceberg.schema import Schema
from pyiceberg.types import LongType, NestedField
import pymysql


BEFORE = [(1, 80), (2, 50)]
CURRENT = [(1, 80)]
# This fixture keeps two data files after a copy-on-write deletion.
ALL_FILES = [(1, 80), (1, 80), (2, 50)]


def check(label, rows, expected):
    rows = [tuple(row) for row in rows]
    if rows != expected:
        raise AssertionError(f"{label}: expected {expected}, got {rows}")
    print(f"PASS {label}: {rows}")


def check_arrow(label, batch, expected):
    check(label, sorted(zip(batch["order_id"].to_pylist(), batch["amount"].to_pylist())), expected)


def snapshots(root, batch):
    cat = load_catalog("lab", type="sql", uri="sqlite:///" + str(root / "catalog.db"),
                       warehouse=(root / "warehouse").as_uri())
    cat.create_namespace("shop")
    schema = Schema(NestedField(1, "order_id", LongType()), NestedField(2, "amount", LongType()))
    table = cat.create_table("shop.orders", schema)
    table.append(batch)
    before = table.current_snapshot().snapshot_id
    table.delete("order_id = 2")
    after = table.current_snapshot().snapshot_id
    print(f"Iceberg snapshots {before} -> {after}")
    check_arrow("Iceberg before", table.scan(snapshot_id=before).to_arrow(), BEFORE)
    iceberg = table.scan(snapshot_id=after).to_arrow()
    check_arrow("Iceberg current", iceberg, CURRENT)

    path = str(root / "delta")
    write_deltalake(path, batch)
    orders = DeltaTable(path)
    orders.delete("order_id = 2")
    if orders.version() != 1:
        raise AssertionError("Expected Delta version 1")
    check_arrow("Delta v0", DeltaTable(path, version=0).to_pyarrow_table(), BEFORE)
    delta = DeltaTable(path, version=1).to_pyarrow_table()
    check_arrow("Delta v1", delta, CURRENT)

    # Each handoff is a single materialized result outside the table directory.
    paths = {}
    for name, data, physical in [
        ("iceberg", iceberg, root / "warehouse" / "shop" / "orders" / "data"),
        ("delta", delta, root / "delta"),
    ]:
        paths[name + "_all"] = (physical / "*.parquet", ALL_FILES)
        output = root / (name + "_current.parquet")
        pq.write_table(data, output)
        paths[name + "_current"] = (output, CURRENT)
    return paths


def evolve_schema(root, db, batch):
    # A separate pair of files. The second swaps column order and adds a field.
    parts = root / "parts"
    parts.mkdir()
    pq.write_table(batch.slice(0, 1), parts / "a.parquet")
    newer = batch.slice(1, 1).select(["amount", "order_id"])
    pq.write_table(newer.append_column("channel_id", pa.array([9])), parts / "b.parquet")
    merged = db.execute("SELECT order_id, amount, channel_id "
                        "FROM read_parquet(?, union_by_name=true) ORDER BY order_id",
                        [str(parts / "*.parquet")]).fetch_arrow_table()
    check_arrow("DuckDB common columns", merged, BEFORE)
    check("DuckDB merged columns", list(zip(merged["order_id"].to_pylist(),
                                           merged["channel_id"].to_pylist())),
          [(1, None), (2, 9)])
    pq.write_table(merged, root / "aligned.parquet")


def check_schema(cur, root):
    fields = "(order_id BIGINT, amount BIGINT, channel_id BIGINT)"
    parts = str(root / "parts" / "*.parquet")
    cur.execute(f"CREATE EXTERNAL TABLE mixed {fields} "
                "INFILE{'filepath'=%s,'format'='parquet'}", (parts,))
    try:
        cur.execute("SELECT order_id, amount, channel_id FROM mixed ORDER BY order_id")
        # Newer engines might implement null filling. Validate any successful result.
        check("MatrixOne mixed files", cur.fetchall(), [(1, 80, None), (2, 50, 9)])
    except pymysql.MySQLError as error:
        if error.args[0] != 20301 or "column channel_id not found" not in str(error):
            raise
        print("Observed missing channel_id on older file:", error.args[0])
    cur.execute("CREATE EXTERNAL TABLE shared_columns (order_id BIGINT, amount BIGINT) "
                "INFILE{'filepath'=%s,'format'='parquet'}", (parts,))
    cur.execute("SELECT order_id, amount FROM shared_columns ORDER BY order_id")
    check("MatrixOne shared columns", cur.fetchall(), BEFORE)
    cur.execute(f"CREATE TABLE normalized {fields}")
    cur.execute("LOAD DATA INFILE {'filepath'=%s,'format'='parquet'} INTO TABLE normalized",
                (str(root / "aligned.parquet"),))
    cur.execute("SELECT order_id, amount, channel_id FROM normalized ORDER BY order_id")
    check("MatrixOne aligned", cur.fetchall(), [(1, 80, None), (2, 50, 9)])


def stage_replay(cur, stage):
    cur.execute("CREATE TABLE landing (order_id BIGINT, amount BIGINT)")
    load = (f"LOAD DATA INFILE 'stage://{stage}/orders.csv' INTO TABLE landing "
            "FIELDS TERMINATED BY ',' IGNORE 1 LINES")
    query = "SELECT order_id, amount FROM landing ORDER BY order_id"
    cur.execute(load)
    cur.execute(query)
    check("MatrixOne first load", cur.fetchall(), BEFORE)
    cur.execute(load)
    cur.execute(query)
    check("MatrixOne repeated load", cur.fetchall(), sorted(BEFORE * 2))
    # Reset only our disposable landing table. Reload a complete input each time.
    cur.execute("CREATE TABLE published (order_id BIGINT PRIMARY KEY, amount BIGINT)")
    for attempt in (1, 2):
        cur.execute("TRUNCATE TABLE landing")
        cur.execute(load)
        cur.execute(query)
        check(f"landing {attempt}", cur.fetchall(), BEFORE)
        cur.execute("START TRANSACTION")
        try:
            cur.execute("DELETE FROM published")
            cur.execute("INSERT INTO published SELECT order_id, amount FROM landing")
            cur.execute("COMMIT")
        except Exception:
            cur.execute("ROLLBACK")
            raise
        cur.execute("SELECT order_id, amount FROM published ORDER BY order_id")
        check(f"published {attempt}", cur.fetchall(), BEFORE)


def check_matrixone(root, paths):
    # Run only on a local disposable instance with the same filesystem.
    opts = dict(host="127.0.0.1", port=int(os.getenv("MO_PORT", "6001")),
                user=os.environ["MO_USER"], autocommit=True, read_timeout=30,
                password=os.getenv("MO_PASSWORD") or getpass("Local MatrixOne password: "))
    token = uuid4().hex[:12]
    db, stage = "cmp_lake_" + token, "cmp_stage_" + token
    with pymysql.connect(**opts) as conn, conn.cursor() as cur, ExitStack() as cleanup:
        cur.execute("SELECT VERSION(), git_version()")
        print("MatrixOne", cur.fetchone(), db, stage)
        cur.execute(f"CREATE DATABASE {db}")
        cleanup.callback(cur.execute, f"DROP DATABASE {db}")
        cur.execute(f"USE {db}")
        cur.execute(f"CREATE STAGE {stage} URL = %s", (root.as_uri() + "/",))
        cleanup.callback(cur.execute, f"DROP STAGE {stage}")
        stage_replay(cur, stage)
        check_schema(cur, root)
        for name, (path, expected) in paths.items():
            cur.execute(f"CREATE EXTERNAL TABLE {name} (order_id BIGINT, amount BIGINT) "
                        "INFILE{'filepath'=%s,'format'='parquet'}", (str(path),))
            cur.execute(f"SELECT order_id, amount FROM {name} ORDER BY order_id, amount")
            check("MatrixOne " + name, cur.fetchall(), expected)
        cur.execute("CREATE TABLE local_copy (order_id BIGINT PRIMARY KEY, amount BIGINT)")
        cur.execute("LOAD DATA INFILE {'filepath'=%s,'format'='parquet'} INTO TABLE local_copy",
                    (str(paths["iceberg_current"][0]),))
        cur.execute("SELECT order_id, amount FROM local_copy ORDER BY order_id")
        check("MatrixOne materialized copy", cur.fetchall(), CURRENT)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--mo", action="store_true", help="also test a local MatrixOne instance")
    with_mo = args.parse_args().mo
    with TemporaryDirectory(prefix="order_lab_") as directory:
        root = Path(directory).resolve()
        shutil.copyfile(Path(__file__).with_name("orders.csv"), root / "orders.csv")
        batch = csv.read_csv(root / "orders.csv")
        check_arrow("input", batch, BEFORE)
        paths = snapshots(root, batch)
        with duckdb.connect() as db:
            evolve_schema(root, db, batch)
            for name, (path, expected) in paths.items():
                rows = db.execute("SELECT order_id, amount FROM read_parquet(?) "
                                  "ORDER BY order_id, amount", [str(path)]).fetchall()
                check("DuckDB " + name, rows, expected)
        if with_mo:
            check_matrixone(root, paths)


if __name__ == "__main__":
    main()
