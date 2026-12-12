# Replaying one file with Snowflake COPY and MatrixOne Stage

[Comparison guide](README.md) · [中文](../zh/stage-copy.md)

[orders.csv](../examples/lake/orders.csv) contains orders worth 80 and 50. A connection drops after a successful load. An operator repeats the command. How can the report still show two orders totaling 130?

| Check | Snowflake named internal stage | MatrixOne v4.2.9 local stage |
| --- | --- | --- |
| File location | The client uploads a local file with `PUT` | Register a path readable by the server. Creating a stage transfers no files. |
| Load | `COPY INTO ... FROM @stage` | `LOAD DATA INFILE 'stage://...'` |
| Immediate replay | Documentation indicates an unchanged file with valid load metadata on the same target should be skipped unless forced | The landing table without a primary key went from 2 to 4 rows and from 130 to 260 |
| Evidence | Product documentation and a proposed script | Standalone test, including two complete replacements |

## Run the MatrixOne experiment

From the repository root, prepare an environment with Bash and Python 3.12. The first run covers only local lake tables and DuckDB.

```bash
python3.12 -m venv .venv-lake
. .venv-lake/bin/activate
python -m pip install -r comparisons/examples/lake/requirements.txt
python comparisons/examples/lake/check.py
```

Start a disposable MatrixOne v4.2.9 instance. Adjust the port and account below. A prompt reads the password unless `MO_PASSWORD` is set. The script connects only to `127.0.0.1`. The service must read the Python temporary directory at the same absolute path. The simplest setup uses the same OS account on one host. For containers, mount a shared directory at the same path and point `TMPDIR` to it.

```bash
export MO_USER=root
export MO_PORT=6001
python comparisons/examples/lake/check.py --mo
```

Server file operations require the active `moadmin` role in the `sys` account. Use an isolated test instance. The script generates unique database and stage names and cleans up its objects and temporary files on exit. After an abrupt stop, verify names in the log before cleanup. See [server file privileges](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Security/role-priviledge-management/sql-file-access.html).

The [stage_replay function](../examples/lake/check.py) loads the same file twice, then shows one writer publishing a complete batch. Look for `first load`, `repeated load` and `published 2`. The final value should be `[(1, 80), (2, 50)]`.

1. Empty the dedicated landing table before each fresh load. Verify all keys and values.
2. In a transaction, delete the previous contents of the published table, insert the complete validated batch and commit. Both runs yield two rows.
3. Use this only for small, full replacements. For incremental changes, process business keys and revisions and record batch identity, input checksum and publication state. Resolve unknown commits by checking that state before retrying. Concurrent writers also need coordinated batch ownership.

## Check MatrixOne replay with SQL alone

To skip Python, run these statements individually in a single session on an isolated instance. Replace the stage URL with the server-visible directory containing the [CSV](../examples/lake/orders.csv), including the trailing slash. Use unused database and stage names. Stop if any creation fails. The final statements drop the stage mapping and test database and leave the source CSV in place.

```sql
CREATE DATABASE cmp_stage_retry;
USE cmp_stage_retry;
CREATE STAGE cmp_inbox URL = 'file:///absolute/path/lake/';
CREATE TABLE landing (order_id BIGINT, amount BIGINT);
LOAD DATA INFILE 'stage://cmp_inbox/orders.csv' INTO TABLE landing
    FIELDS TERMINATED BY ',' IGNORE 1 LINES;
SELECT COUNT(*), SUM(amount) FROM landing;
LOAD DATA INFILE 'stage://cmp_inbox/orders.csv' INTO TABLE landing
    FIELDS TERMINATED BY ',' IGNORE 1 LINES;
SELECT COUNT(*), SUM(amount) FROM landing;
DROP STAGE cmp_inbox;
DROP DATABASE cmp_stage_retry;
```

Expect `2, 130` followed by `4, 260`. The experiment deliberately uses a landing table without a primary key to demonstrate append behavior. The full replacement experiment above uses a separate published table with a primary key.

## Compare with Snowflake

The following instructions use product documentation. They have not been executed on Snowflake. Use a client that supports `PUT`, an active warehouse and an empty test schema with table and stage creation privileges. Use one session, substitute an absolute client path and choose unused names. Stop if creation fails.

```sql
CREATE TEMPORARY STAGE cmp_orders_stage;
CREATE TEMPORARY TABLE cmp_orders_load (order_id NUMBER, amount NUMBER);
PUT file:///absolute/path/orders.csv @cmp_orders_stage AUTO_COMPRESS=FALSE;
COPY INTO cmp_orders_load FROM @cmp_orders_stage
  FILES = ('orders.csv') FILE_FORMAT = (TYPE = CSV SKIP_HEADER = 1);
SELECT COUNT(*), SUM(amount) FROM cmp_orders_load;
COPY INTO cmp_orders_load FROM @cmp_orders_stage
  FILES = ('orders.csv') FILE_FORMAT = (TYPE = CSV SKIP_HEADER = 1);
SELECT COUNT(*), SUM(amount) FROM cmp_orders_load;
DROP TABLE cmp_orders_load;
DROP STAGE cmp_orders_stage;
```

Both queries should return `2, 130`. Keep the COPY outputs and query IDs. Snowflake documents a 64-day lifetime for load metadata. Check the rules for older files of uncertain status. `FORCE=TRUE` can request a reload. A file-level skip cannot detect duplicate orders in another file.

See [PUT](https://docs.snowflake.com/en/sql-reference/sql/put), [COPY INTO](https://docs.snowflake.com/en/sql-reference/sql/copy-into-table) and [load metadata](https://docs.snowflake.com/en/user-guide/data-load-considerations-load). For multiple Parquet batches, check [schema changes](parquet-schema.md).
