# MatrixOne 与 TiDB 的混合负载对比

[返回选型指南](README.md) · [English](../en/tidb.md)

假设订单服务持续写入，报表同时按门店汇总销售额。选型要回答两个问题。已确认订单多久能出现在报表里？报表运行时，下单请求的尾延迟还能否达标？

这里对照 MatrixOne 的 HTAP 架构和 TiDB 自建集群中配置 TiFlash 的路径。下表依据产品文档，后文给出可在目标集群执行的实验设计。

## 报表如何读到订单

| 检查点 | MatrixOne | TiDB 配置 TiFlash |
| --- | --- | --- |
| 数据路径 | 计算节点（CN）按快照读取对象和可见变更。事务节点（TN）提供 Logtail，向订阅 CN 传递已提交的变更。 | TiKV 保存行式数据。可按表设置 TiFlash 列式副本数，TiFlash 通过 Raft Learner 异步复制。 |
| 读取一致性 | 读取结果受事务快照和所需变更进度影响。用新的报表事务检查提交后的可见性。 | TiFlash 读取通过 Raft 索引校验和 MVCC 保证快照一致性。观察等待时间及实际选择的读取引擎。 |
| 负载分配 | 可用 Proxy 标签把不同连接路由到不同 CN 组。事务、日志和对象存储仍可能承受共享负载。 | 确认目标表的 TiFlash 副本已就绪，核对执行计划实际访问 TiKV 还是 TiFlash。把副本构建和同步的资源开销计入测试。 |

架构说明见 [MatrixOne HTAP](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Overview/feature/key-feature-htap.html)、[CN 分组](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Deploy/mgmt-cn-group-using-proxy.html)、[TiFlash 原理](https://docs.pingcap.com/tidb/stable/tiflash-overview/)和[按表配置副本](https://docs.pingcap.com/tidb/stable/create-tiflash-replicas/)。

## 用同一组订单测量

1. 固定版本、计算和存储资源、复制策略、订单量、热门门店占比和写入速率。创建订单时用唯一订单号。另准备撤单和金额更正，保存预期的有效订单数及金额。
2. 依次运行只写订单、只跑报表、二者同时运行三组测试。对每组保存执行计划、缓存状态、持续时间和错误。检查 TiDB 实际使用的引擎及 MatrixOne 的连接路由与执行节点。
3. 用同一个客户端时钟记录订单提交成功时间。从独立连接反复开启新事务，在目标读取路径上核对该订单号和版本。首次匹配时间减去提交确认时间，得到观测到的可见延迟。记录轮询间隔、超时和未匹配数。
4. 按同一批已提交的订单对账。比较混合压力下的下单 P99、成功吞吐、报表 P95 和可见延迟分布。用单独运行时的数据量化干扰。

已有 TiKV 集群且能给部分表配置列式副本时，可从这些表的副本构建和计划选择开始评估。计划在共享存储上分组运行写入和查询时，重点验证 CN 分组后共享组件的余量。跨节点验证可参考 [MatrixOne 跨 CN 实验](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Tutorial/kernel-cross-cn-lab.html)。

用[四库订单对账](order-replay.md)核对撤单、重复投递和迟到更正，再替换成实际业务样本。
