# Choosing a database with MatrixOne comparison labs

[中文](../zh/README.md) · [Repository home](../../README.md)

Start with [reconciling orders across four databases](order-replay.md). This single read-only query runs on any of the four engines without creating tables. Check whether replaying an old order after a cancellation adds it back to sales.

These labs use standalone MatrixOne v4.2.9 (`6c05e42`, Linux x86_64). They run independently of the [v4.2.4 interactive demos](../../demo/README.md) and older scripts in this repository. Run examples that create and remove objects in an isolated environment.

## Choose a question

| Decision | Start here | Evidence available |
| --- | --- | --- |
| When totals differ, should I investigate the calculation or replication progress first? | [Order reconciliation](order-replay.md) | Four engines, ten checkpoints, SQL and expected results |
| Can the existing MySQL application switch writers directly? | [Four MySQL migration checks](mysql.md) | Tested concurrent sessions, DDL rollback, case matching and integer bounds. Aurora notes use product documentation only. |
| Does reporting require every historical revision? | [ClickHouse order analytics](clickhouse.md) | Tested ReplacingMergeTree and a history table with a composite primary key |
| Can reporting and checkout share one deployment? | [TiDB and MatrixOne mixed workloads](tidb.md) | Architecture references and a proposed cluster test |
| How do I retrieve documents only for the current team? | [PostgreSQL with pgvector](pgvector.md) | Tested filters, updates and deletes without approximate indexes |
| How can reviewers inspect data changes before merging? | [Dolt and MatrixOne branches](dolt.md) | Tested a local repository and a table branch, including diffs and merge results |
| Keep the original database, add analytics or consolidate? | [Cost of three designs](cost.md) | Cost worksheet and node-hour example |
| How does losing a server differ from losing a site? | [Availability and recovery](recovery.md) | Failure scenarios and acceptance steps for deployment-specific drills |

## Files, historical versions and time series

| Decision | Comparison | Evidence available |
| --- | --- | --- |
| Can I load one CSV twice? | [Snowflake COPY and MatrixOne Stage](stage-copy.md) | Tested repeated loads and replacement in MatrixOne. Snowflake uses product documentation. |
| How do older Parquet files handle a new field? | [DuckDB and MatrixOne schema alignment](parquet-schema.md) | Tested column order, missing fields and null filling |
| Why can a file scan overcount after cancellation? | [Iceberg, Delta Lake and Parquet](lake-snapshots.md) | Real local table deletes and historical reads, exported files read by DuckDB and MatrixOne |
| Can reviewers try corrections while leaving a cancellation in effect? | [Snowflake Time Travel and MatrixOne snapshots](time-travel.md) | Tested historical queries and cloning in MatrixOne. Snowflake uses product documentation. |
| Which calibration applies at sampling time? | [Time-series joins in MatrixOne, DuckDB and PostgreSQL](asof.md) | Three engines, two cutoffs and seven readings per run |
| Are constant fixture aggregates correct? | [Filtered UNION ALL release check](union-check.md) | v4.2.9 discrepancy, alternative formulation and two independent controls |

## Adapt the labs

1. Keep the current writer during evaluation. Record drivers, isolation, topology, indexes, volume and recovery targets. If an application requires repeatable reads, start with the two-session MySQL test.
2. Define expected results. Compare keys, amounts, cancellations and duplicate business effects using identical changes. Track the source position received separately to distinguish late data from incorrect calculations.
3. Test transactions, reports and then both concurrently. Record successful throughput, transaction P99, report P95, visibility lag, errors and timeouts. Keep plans and cache state for each run.
4. Compare the resources and operator time needed to meet the same objectives. Include the existing design as a candidate if it meets the requirements.

The small fixtures test results and semantics. Measure latency, throughput, cost and availability on the intended deployment.
