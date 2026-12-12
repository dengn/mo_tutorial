# 高可用性与故障恢复

[返回选型指南](README.md) · [English](../en/recovery.md)

订单已提交，客户端却在收到响应前断开。对业务来说，重新连上数据库只是恢复的第一步。还需要确认这笔订单是否生效，避免重试时重复扣款，并验证新订单和报表都能继续运行。

## 先确定要比较的故障

在相同的故障范围内比较各方案。记录版本、副本所在的机器和可用区、存储后端、代理、客户端重试策略以及演练时的负载。参见[推荐生产拓扑](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Deploy/deployment-topology/recommended-prd-deployment-topology.html)和[部署验收](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Deploy/deployment-topology/production-readiness.html)。

| 故障范围 | 影响与验证 |
| --- | --- |
| 单个 CN 或 Proxy 失效 | 检查新连接能否路由到其他可用节点。单独核对中断的连接、在途事务和重试结果。 |
| 一个 LogService 投票副本失效 | 三个投票副本中，其余两个互通时仍可组成多数派。检查选主和提交延迟，并验证副本恢复。失去多数派时应单独记录写入中断。 |
| 单 TN 部署中的 TN 重启 | 事务服务需要恢复。记录从故障发生到事务重新可提交的时间，以及报表恢复到目标数据进度的时间。 |
| 共享对象存储不可达 | 分别检查需要读取未缓存对象的查询、写入、后台刷新和恢复。验证存储自身的故障域、冗余策略和访问路径。 |
| 整个站点失联 | 确认原站点已被隔离，核对备站可恢复的数据进度。接管后有新写入时，回切前还需同步并核对这部分变更。 |

## 组件与故障域

Kubernetes 可以重新调度工作负载。恢复时间还受剩余资源、卷挂载、日志恢复和入口路由影响。将副本分布在独立故障域，核对日志组、对象存储、网络和控制面是否存在共同依赖。使用 MinIO 时，按实际纠删码组和可用磁盘检查读写条件。参见 [Kubernetes 高可用拓扑](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/ha-topology/)。

## 记录恢复结果

1. 先规定允许的数据损失窗口（RPO）和允许的业务中断时间（RTO）。在独立演练环境持续提交带唯一业务键的订单，把请求、提交确认时间和结果保存在故障域外。
2. 恢复后检查最后一个完整、一致的恢复点，记录它距故障时刻的时间。逐笔核对已确认写入，列出缺失和重复的业务键。对于提交结果未知的请求，先按业务键查询，再决定是否重试。
3. 从故障发生开始计时，直到客户端能持续提交和读取、延迟恢复达标且数据核对通过。单独记录检测、隔离、服务恢复和应用重连时间。按相同口径报告现有系统和候选方案的结果。

涉及备份或跨站恢复时，分别执行[恢复演练](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Maintain/backup-restore/recovery-drill.html)与[站点接管和回切](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Maintain/backup-restore/site-failover-failback.html)。把备用资源和演练工时计入[成本比较](cost.md)。
