# Mixed workloads on MatrixOne and TiDB

[Comparison guide](README.md) · [中文](../zh/tidb.md)

An order service keeps accepting purchases while a report aggregates sales by store. How soon will an acknowledged order appear in the report? Will checkout tail latency stay within its budget during the report?

This comparison covers the MatrixOne HTAP architecture and a self-managed TiDB cluster with TiFlash. The table summarizes product documentation. The procedure below is a proposed experiment for your clusters.

## How a report sees an order

| Check | MatrixOne | TiDB with TiFlash |
| --- | --- | --- |
| Data path | Compute nodes (CNs) read objects and visible changes at a snapshot. Transaction nodes (TNs) supply Logtail updates to subscribing CNs. | TiKV stores row data. Configure columnar TiFlash replicas per table. TiFlash replicates asynchronously through Raft Learner. |
| Read consistency | Visibility depends on the transaction snapshot and progress through the required changes. Start a fresh reporting transaction to check a commit. | TiFlash validates the Raft index and uses MVCC for snapshot consistency. Observe wait time and the engine chosen for the query. |
| Workload placement | Proxy labels can route connections to separate CN groups. Transactions, logging and object storage can still share load. | Check replica readiness and whether the plan reads TiKV or TiFlash. Include replica build and replication costs. |

See [MatrixOne HTAP](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Overview/feature/key-feature-htap.html), [CN groups](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Deploy/mgmt-cn-group-using-proxy.html), [TiFlash architecture](https://docs.pingcap.com/tidb/stable/tiflash-overview/) and [per-table replica configuration](https://docs.pingcap.com/tidb/stable/create-tiflash-replicas/).

## Measure the same orders

1. Fix versions, compute and storage capacity, replication policy, order count, store skew and write rate. Assign unique order IDs. Include cancellations and corrections, keeping the expected count and total for active orders.
2. Run writes alone, reports alone and then both concurrently. Save plans, cache state, duration and errors for each phase. Check the selected TiDB engine and MatrixOne connection routing and execution nodes.
3. Record the commit acknowledgement on one client clock. From an independent connection, start a fresh transaction for each poll and check the order ID and version on the target read path. Subtract the acknowledgement time from the first matching observation on the same clock. Record the polling interval, timeouts and missing orders.
4. Reconcile the same set of committed orders. Compare checkout P99 latency, successful throughput, report P95 latency and the visibility lag distribution under mixed load. Use the isolated runs to quantify interference.

For an existing TiKV deployment where a few tables need columnar replicas, start by evaluating replica build and plan selection for those tables. For compute groups over shared storage, measure the headroom in shared components after routing traffic to separate CN groups. See the [MatrixOne cross-CN experiment](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Tutorial/kernel-cross-cn-lab.html).

Use the [four-engine reconciliation lab](order-replay.md) to check cancellations, duplicates and late revisions before substituting production-like fixtures.
