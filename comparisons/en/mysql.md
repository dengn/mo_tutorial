# Four checks before migrating from MySQL to MatrixOne

[Comparison guide](README.md) · [中文](../zh/mysql.md)

> Use an isolated test environment. If a name already exists, stop and choose a fresh name. Only remove objects created for this run.

An inventory application may depend on repeat reads within a transaction or on the database rejecting out-of-range quantities. Each of the following differences can affect business results even when the existing driver connects successfully.

The experiments used Linux x86_64, MySQL Community Server 8.0.46 with InnoDB, MatrixOne v4.2.9 (`6c05e42`, standalone with the packaged launch configuration) and PyMySQL 1.2.4. Both systems had autocommit enabled and used their default transaction settings. The observations apply to these configurations.

## Identify the deployment

This lab uses a single MySQL instance with InnoDB. If you already rely on read replicas, sharding middleware or a managed service, add the production topology as a separate baseline. The following deployment notes are based on product documentation.

| Deployment | Connections and storage | What to retest |
| --- | --- | --- |
| Single MySQL instance | Reads and writes reach the same instance. | Lock waits, cache behavior and tail latency when reports overlap hot updates. |
| Standard Amazon Aurora cluster | A primary instance handles writes. Read replicas share the cluster volume. | Endpoint choice, read-after-write behavior and connection recovery during failover. |
| Distributed MatrixOne | Clients connect to compute nodes (CNs). Transaction nodes handle transactions. Logs and object storage provide durability. | CN routing, cross-node visibility, reconnection and confirmation of commit outcomes. |

See [Aurora cluster architecture](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Aurora.Overview.html), [MatrixOne architecture](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Overview/architecture/matrixone-architecture-design.html) and the [cross-CN experiment](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Tutorial/kernel-cross-cn-lab.html).

## Which quantity does a second read see?

Open connections A and B to the same instance. Repeat the experiment on each system. Choose an unused database name and initialize the fixture in A.

```sql
CREATE DATABASE mo_compare_inventory;
USE mo_compare_inventory;
CREATE TABLE inventory (id INT PRIMARY KEY, qty INT NOT NULL);
INSERT INTO inventory VALUES (1, 10);
SELECT VERSION(), @@transaction_isolation, @@autocommit;
```

Run `USE mo_compare_inventory;` in B. Follow the order below and wait for each statement to return.

| Step | Connection | SQL |
| --- | --- | --- |
| 1 | A | `START TRANSACTION;` |
| 2 | A | `SELECT qty FROM inventory WHERE id = 1;` |
| 3 | B | `START TRANSACTION;` |
| 4 | B | `UPDATE inventory SET qty = 8 WHERE id = 1;` |
| 5 | B | `COMMIT;` |
| 6 | A | `SELECT qty FROM inventory WHERE id = 1;` |
| 7 | A | `COMMIT;` |
| 8 | A | `SELECT qty FROM inventory WHERE id = 1;` |

| Quantity read by A | Step 2 | Step 6 | Step 8 |
| --- | --- | --- | --- |
| MySQL InnoDB | 10 | 10 | 8 |
| MatrixOne | 10 | 8 | 8 |

Both systems reported `REPEATABLE-READ` in `@@transaction_isolation`. These are ordinary reads. At this isolation level, InnoDB reuses the snapshot established by the first consistent read. MatrixOne visibility depends on the runtime transaction mode. In this run the second read saw B's commit. If the first read drives a stock deduction, also test conditional updates, affected rows and inventory after retries with two concurrent writers. See [InnoDB isolation levels](https://dev.mysql.com/doc/refman/8.0/en/innodb-transaction-isolation-levels.html) and [MatrixOne transaction modes](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Develop/Transactions/matrixone-transaction-overview/isolation-level.html).

## What survives a rollback after creating a table?

Continue in A with the quantity at 8.

```sql
START TRANSACTION;
UPDATE inventory SET qty = 6 WHERE id = 1;
CREATE TABLE batch_log (id INT PRIMARY KEY);
ROLLBACK;
SELECT qty FROM inventory WHERE id = 1;
SHOW TABLES LIKE 'batch_log';
```

MySQL returned 6 and listed `batch_log`. A regular `CREATE TABLE` implicitly commits the preceding transaction. MatrixOne returned 8 and listed no new table. Review upgrades that interleave DML and DDL, and test recovery for each kind of DDL used. See [MySQL implicit commits](https://dev.mysql.com/doc/refman/8.0/en/implicit-commit.html) and [MatrixOne compatibility](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Overview/feature/mysql-compatibility.html).

## How many customer codes match across case variants?

```sql
CREATE TABLE customer (
    id INT PRIMARY KEY,
    code VARCHAR(20) COLLATE utf8mb4_0900_ai_ci
);
INSERT INTO customer VALUES (1,'Alpha'), (2,'alpha'), (3,'ALPHA');
SELECT id FROM customer WHERE code = 'alpha' ORDER BY id;
SELECT COUNT(DISTINCT code) FROM customer;
```

MySQL matched IDs 1, 2 and 3 and counted one distinct code. MatrixOne matched ID 2 and counted three. Agree on normalization rules before migration and verify lookups, unique key conflicts and joins. See [MySQL collation names](https://dev.mysql.com/doc/refman/8.0/en/charset-collation-names.html) and [MatrixOne collations](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Reference/SQL-Reference/Other/SHOW-Statements/show-collation.html).

## What happens outside the MEDIUMINT range?

Execute each statement separately and continue after the expected error. The maximum signed MySQL `MEDIUMINT` is 8388607. Check strict mode with `SELECT @@SESSION.sql_mode;`. Both sessions included `STRICT_TRANS_TABLES`.

```sql
CREATE TABLE quantities (id INT PRIMARY KEY, qty MEDIUMINT);
INSERT INTO quantities VALUES (1, 8388608);
SELECT * FROM quantities;
```

MySQL returned error `1264` and the table was empty. MatrixOne represented the column as `INT` and stored `8388608`. If the limit is a business rule, validate it explicitly on writes and test the maximum valid value and its successor. See [MySQL integer ranges](https://dev.mysql.com/doc/refman/8.0/en/integer-types.html) and [MatrixOne data types](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Reference/Data-Types/data-types.html).

Close B and run `DROP DATABASE mo_compare_inventory;` in A to remove the test database you created.

## Choose the migration scope

- Once the application's critical queries and transactions pass, rehearse the [migration](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Tutorial/mysql-migration-lab.html), including the initial copy, incremental changes and cutover. If the goal is reporting, start by keeping MySQL as the writer and test lag and restart behavior with MySQL → Flink CDC → MatrixOne.
- Native `CREATE CDC` in MatrixOne v4.2.9 uses MatrixOne as the source and can replicate to MySQL or MatrixOne. Inbound changes from MySQL need a source log reader. See the [CDC overview](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Maintain/cdc/cdc-overview.html) and [replication direction and recovery tests](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Tutorial/production-cdc-validation.html).
- Budget for changes to triggers, stored procedures and MySQL events. MatrixOne supports [SQL and Starlark stored procedures](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Overview/feature/stored-procedures.html) and [native SQL tasks](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Overview/feature/sql-tasks.html). Scheduled jobs run at different times from triggers inside a transaction. Verify driver behavior, metadata and [GUI operations](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Develop/connect-mo/database-client-workflows.html) individually.
