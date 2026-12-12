# High availability and recovery

[Comparison guide](README.md) · [中文](../zh/recovery.md)

An order commits, but the client disconnects before receiving the response. After reconnecting, the application needs to establish whether the order took effect, prevent a duplicate charge on retry and verify that new orders and reports can proceed.

## Choose a failure scenario

Compare designs within the same failure scope. Record versions, replica placement across hosts and zones, storage backends, proxies, client retries and the load during the drill. See [production topology](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Deploy/deployment-topology/recommended-prd-deployment-topology.html) and [production readiness](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Deploy/deployment-topology/production-readiness.html).

| Failure scope | Impact and checks |
| --- | --- |
| One CN or Proxy fails | Verify that new connections reach another available node. Check interrupted connections, in-flight transactions and retries separately. |
| One voting LogService replica fails | In a group of three voters the other two can still form a majority if they can communicate. Check leader election, commit latency and replica recovery. Record write interruption after a loss of quorum separately. |
| The TN restarts in a single-TN deployment | Transaction service must recover. Time the interval from failure to successful commits and the time for reports to reach the required data cutoff. |
| Shared object storage becomes unreachable | Check queries that need uncached objects, writes, background flushes and recovery separately. Verify storage failure domains, redundancy and access paths. |
| A site becomes unreachable | Confirm that the original site is fenced and determine the recovery point at the standby. If the standby accepts new writes, synchronize and reconcile those changes before failback. |

## Components and failure domains

Kubernetes can reschedule workloads. Recovery time also depends on spare capacity, volume attachment, log recovery and endpoint routing. Place replicas in independent failure domains and check for shared dependencies across log groups, object storage, networking and the control plane. For MinIO, verify read and write requirements against the actual erasure sets and available disks. See [Kubernetes high availability topologies](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/ha-topology/).

## Record recovery results

1. Set the tolerable data loss window (RPO) and interruption time (RTO). In an isolated drill, continuously submit orders with unique business keys. Store requests, commit acknowledgment times and outcomes outside the failure domain.
2. Identify the last complete, consistent recovery point and measure its distance from the failure time. Reconcile acknowledged writes individually and list missing or duplicate keys. For requests with unknown outcomes, look up the business key before deciding whether to retry.
3. Time the interval from failure until clients can sustain commits and reads within latency targets and reconciliation passes. Record detection, fencing, service recovery and client reconnection times separately. Use the same criteria for the existing system and each candidate.

For backup or cross-site recovery, run [restore drills](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Maintain/backup-restore/recovery-drill.html) and [site failover and failback](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Maintain/backup-restore/site-failover-failback.html) separately. Include standby resources and drill time in the [cost comparison](cost.md).
