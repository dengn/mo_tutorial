# Comparing the cost of mixed workloads

[Comparison guide](README.md) · [中文](../zh/cost.md)

An order service accepts writes every day and runs intensive reports at month end. Specify the same order volume, report scope, checkout P99 latency, reporting deadline, visibility lag and [recovery objectives](recovery.md) for each design. Compare costs only for designs that meet these requirements.

## Keep MySQL, add an analytics database or combine workloads

| Candidate | When to evaluate it | Costs to measure separately |
| --- | --- | --- |
| Run reports on the existing MySQL deployment | Reports meet their deadline and checkout latency stays within budget. | Peak capacity, additional indexes and the impact of report scans on transactions. Include read replicas and replication lag where applicable. |
| MySQL → CDC → analytics database | The writer must stay in place and reports allow some delay. Evaluate ClickHouse and MatrixOne separately as reporting destinations. | Source log retention, connectors, checkpoints, networking, destination storage and compute, replay and reconciliation. Verify how each destination applies changes. |
| MatrixOne for orders and reports | The application passes transaction and SQL compatibility tests and reports can query operational data directly. | Transaction and reporting CNs, TN, LogService, object storage, isolation headroom and spare capacity for failures. Account for migration and cutover separately. |

In the third design, reading the operational tables directly can eliminate a replication job dedicated to this report. Budget separately for any remaining history, cross-system transformation or downstream delivery jobs. See [HTAP data paths](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Overview/feature/key-feature-htap.html), [MySQL migration checks](mysql.md) and [CDC validation](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Tutorial/production-cdc-validation.html).

## Reconcile results before comparing bills

Use the [out-of-order orders example](clickhouse.md) to define the calculation. The expected total using the latest revisions is 130. Add cancellations, replayed deliveries and a new column to each test. Check the results at normal load and at the month-end peak. For designs with a replication pipeline, also test backlog recovery. Measure time to reach the same data cutoff.

Use the same observation window and pricing sources. Count resources included in a managed service only once.

| Item | Calculation |
| --- | --- |
| Compute | For each instance type, multiply instance count by hours and hourly rate. Sum across intervals. Include spare capacity, replication jobs and temporary scaling. |
| Storage | Use the average billable capacity for the billing period. Record tables, indexes, logs, snapshots, backups and retained versions separately. |
| Requests and networking | Price object reads and writes, retrieval volume, cross-zone traffic and egress. |
| Operations and migration | Track hours for maintenance, reconciliation and incident response. Separate one-time application changes, backfill, parallel operation and rollback rehearsals. |

## Example in node-hours

Two groups of three identical compute nodes running all day consume `6 × 24 = 144` node-hours. Suppose the two peaks occur at different times and tests confirm that four nodes of the same size can alternate between allocations of three plus one and one plus three. They consume `4 × 24 = 96` node-hours. Under hourly billing, this line item falls by 48 node-hours, about 33.3%.

This example calculates node-hours only. Measure CPU utilization separately and include the other items in the table in the system total. If overlapping peaks, connection migration or cache warm-up cause latency to exceed the limit, recalculate using the required capacity. See [CN groups](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Deploy/mgmt-cn-group-using-proxy.html) and [mixed workload measurements](tidb.md).

## Account for storage

For the same data, record uncompressed input bytes, table and index bytes after ingestion settles, and billable capacity after updates, deletes and version retention. Record the data distribution and compaction progress. Column compression varies with cardinality, repetition and sort order.

For self-managed object storage, include redundancy. With 12 data shards and four parity shards of equal size, the encoded data takes approximately `16 / 12 = 1.33` times the original space. Allow for metadata, free capacity and repair space separately. For managed storage billed on logical capacity, use the billed amount to avoid counting provider redundancy twice.

Use the [four-engine reconciliation lab](order-replay.md) to check cancellations, duplicates and late revisions before substituting production-like fixtures.
