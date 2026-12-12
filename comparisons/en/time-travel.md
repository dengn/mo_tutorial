# Review a cancellation with Snowflake Time Travel and MatrixOne snapshots

[Comparison guide](README.md) · [中文](../zh/time-travel.md)

A reviewer needs to see both orders before a cancellation and try a price correction. The live order must remain cancelled. First inspect the history, then change an isolated copy.

| Check | Tested on standalone MatrixOne v4.2.9 | Snowflake path from product documentation |
| --- | --- | --- |
| Identify the point in history | Create a named table snapshot before deletion | Within the retention window, use `BEFORE` with the delete query ID |
| Query only | Add `{SNAPSHOT = ...}` after the source table | Add `BEFORE (STATEMENT => ...)` after the source table |
| Try a correction | Clone from that snapshot and update the clone | Clone from the same historical point and update the clone |

## Run on MatrixOne

Use an isolated test instance with an unused database and snapshot name. Execute in order in one session. Stop on any creation error. The final two statements remove the test snapshot and the entire test database.

```sql
CREATE DATABASE cmp_time_travel;
USE cmp_time_travel;
CREATE TABLE orders (order_id BIGINT PRIMARY KEY, amount BIGINT);
INSERT INTO orders VALUES (1,80),(2,50);
CREATE SNAPSHOT cmp_before_cancel FOR TABLE cmp_time_travel orders;
DELETE FROM orders WHERE order_id = 2;
SELECT SUM(amount) FROM orders;
SELECT SUM(amount) FROM orders {SNAPSHOT = 'cmp_before_cancel'};
CREATE TABLE cmp_time_travel.trial CLONE cmp_time_travel.orders {SNAPSHOT = 'cmp_before_cancel'};
UPDATE trial SET amount = 70 WHERE order_id = 1;
SELECT SUM(amount) FROM trial;
SELECT SUM(amount) FROM orders;
DROP SNAPSHOT cmp_before_cancel;
DROP DATABASE cmp_time_travel;
```

The four totals were `80, 130, 120, 80`. The live table contains only 80. The pre-delete snapshot contains 80 and 50. Changing 80 to 70 on the clone gives 120. Reading the live table again still returns 80. See [table snapshots](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Reference/SQL-Reference/Data-Definition-Language/create-snapshot.html) and [cloning](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Reference/SQL-Reference/Data-Definition-Language/create-clone.html).

## Compare on Snowflake

The proposed script is based on [Time Travel](https://docs.snowflake.com/en/user-guide/data-time-travel) and [CREATE CLONE](https://docs.snowflake.com/en/sql-reference/sql/create-clone). It has not been run in a Snowflake account. Use an empty test schema with retention enabled, an active warehouse and autocommit. Run the first block and copy the query ID of this `DELETE` from query history.

```sql
CREATE TABLE cmp_tt_orders (order_id NUMBER, amount NUMBER);
INSERT INTO cmp_tt_orders VALUES (1,80),(2,50);
DELETE FROM cmp_tt_orders WHERE order_id = 2;
```

Replace both `<delete_query_id>` values with that same ID. Expect totals of 80, 130, 120 and 80. Remove only the two tables created for this run after inspection.

```sql
SELECT SUM(amount) FROM cmp_tt_orders;
SELECT SUM(amount) FROM cmp_tt_orders BEFORE (STATEMENT => '<delete_query_id>');
CREATE TABLE cmp_tt_trial CLONE cmp_tt_orders BEFORE (STATEMENT => '<delete_query_id>');
UPDATE cmp_tt_trial SET amount = 70 WHERE order_id = 1;
SELECT SUM(amount) FROM cmp_tt_trial;
SELECT SUM(amount) FROM cmp_tt_orders;
DROP TABLE cmp_tt_trial;
DROP TABLE cmp_tt_orders;
```

## Before migrating

This MatrixOne procedure requires a named snapshot taken before the change. If investigations normally start after a mistake, rehearse whether available recovery points cover the incident. Check clone privileges, retention and additional storage. To merge corrections into the original table, review concurrent changes with the [branch comparison](dolt.md). Test [site recovery](recovery.md) separately.
