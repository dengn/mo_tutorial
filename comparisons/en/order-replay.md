# Reconciling orders across four databases after a cancellation and replay

[Comparison guide](README.md) · [中文](../zh/order-replay.md)

Order 2 starts at 50 and is cancelled in revision 2. After a restart, the replication job sends revision 1 again. The order should stay cancelled. If a report filters out cancellation rows before choosing the latest revision, it overstates sales by 50.

This lab runs a single read-only query on MatrixOne, MySQL, PostgreSQL and ClickHouse to check whether they agree given the same deliveries. The SQL generates its own input. The lab requires no connector and measures neither real CDC delivery order nor lag or throughput.

## Run any one engine

Start Bash at the repository root. Inspect the [query](../examples/order-replay.sql) and [expected rows](../examples/order-replay.tsv). In a GUI, run the query and compare the four columns in order. The query creates no tables and requires no demo data.

For command-line use, install the relevant client and `diff`. Set the host, user and port variables for the command you choose below. The MySQL client connects to MatrixOne or MySQL and prompts for a password with `-p`. PostgreSQL uses the current connection settings or `PGHOST`, `PGPORT`, `PGUSER` and `PGDATABASE`. ClickHouse runs locally.

```bash
check=comparisons/examples/check-orders.sh

bash "$check" mysql --protocol=TCP -h "$MO_HOST" -P "${MO_PORT:-6001}" -u "$MO_USER" -p -BN
bash "$check" mysql --protocol=TCP -h "$MYSQL_HOST" -P "${MYSQL_PORT:-3306}" -u "$MYSQL_USER" -p -BN
bash "$check" psql -X -qAt -F $'\t' -v ON_ERROR_STOP=1
bash "$check" clickhouse local --format TSV
```

The [checker](../examples/check-orders.sh) compares tab-separated rows without headers. A match prints `PASS: all 10 order checkpoints match`. If it reports a difference, check client headers, row numbers and extra messages before investigating the first mismatched checkpoint.

## Expected results after each delivery

Every event is the complete state of an order. The source assigns a per-order `revision`. The highest revision wins. A replay of the same order and revision must have the same payload. If the amounts disagree, quarantine the conflict and verify the source. Amounts are integers in this example.

| Arrival | Event | Sum of all rows | Active orders | Active amount |
| --- | --- | ---: | ---: | ---: |
| 1 | Order 1, revision 2, amount 80 | 80 | 1 | 80 |
| 2 | Order 2, revision 1, amount 50 | 130 | 2 | 130 |
| 3 | Late revision 1 of order 1, amount 100 | 230 | 2 | 130 |
| 4 | Replay revision 2 of order 1 | 310 | 2 | 130 |
| 5 | Revision 2 cancels order 2 | 310 | 1 | 80 |
| 6 | Replay revision 1 of order 2 | 360 | 1 | 80 |
| 7 | Revision 3 corrects order 1 to 70 | 430 | 1 | 70 |
| 8 | New order 3 also has amount 70 | 500 | 2 | 140 |
| 9 | Revision 4 cancels order 1 | 500 | 1 | 70 |
| 10 | Revision 2 cancels order 3 | 500 | 0 | 0 |

Checkpoint 6 catches a replay that revives a cancelled order. Checkpoint 8 detects `SUM(DISTINCT amount)` collapsing two orders of the same value. Checkpoint 10 requires a row with a zero active amount so that a fully cancelled batch remains distinguishable from a missing report.

## Read the query

1. `deliveries` lists ten messages in arrival order. Each `cutoff_id` represents a checkpoint.
2. For each checkpoint, keep only messages received by then. Partition by checkpoint and order, then number rows by descending business revision and descending arrival sequence.
3. `rn = 1` selects the latest state for each order. Check `cancelled = 0` at this stage. Conditional aggregation preserves a zero when all orders are cancelled.
4. Reconstructing every historical checkpoint produces 55 intermediate rows here. For a single reporting cutoff, rank only the events known by then. Expanding every checkpoint over a large event stream would produce a quadratic intermediate result.

## Applying the results to a design

| Design | Next test |
| --- | --- |
| Run reports directly on MySQL | Measure checkout P99 and report completion times at realistic volumes with and without reporting. |
| Replicate MySQL to an analytics database via CDC | Resume and replay after checkpoint 5. Reconcile at the consumed source position and measure catch-up time. Verify that deletes retain enough information to prevent replay from reviving older versions. |
| Use MatrixOne for transactions and reporting | Start fresh transactions on a separate reporting connection. Verify visibility after commit, compare results across CNs and measure shared resources under mixed load. |

Tested on standalone MatrixOne v4.2.9, MySQL Community 8.0.46, PostgreSQL 17.12 and ClickHouse local 26.8.62.8. All four outputs matched the expected file line by line. See [ClickHouse and MatrixOne](clickhouse.md) for physical table behavior, [costs](cost.md) and [recovery](recovery.md) for deployment trade-offs.
