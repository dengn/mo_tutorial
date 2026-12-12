# MatrixOne 与 ClickHouse 如何汇总乱序订单

[返回选型指南](README.md) · [English](../en/clickhouse.md)

> 在隔离的测试环境中执行。若创建对象时提示名称已存在，请停止并更换名称。清理步骤仅用于本次新建的对象。

订单 1 的第 2 版金额是 80，订单 2 的第 1 版金额是 50。随后订单 1 的旧版本到达，金额是 100。报表要求每个订单只取最高版本，合计应为 **130**。

以下实验使用 ClickHouse local 26.8.62.8 和 MatrixOne v4.2.9（`6c05e42`，单节点）。每个订单的版本号唯一。两个系统采用各自表模型，交付时核对相同的业务结果。

## ClickHouse 的 ReplacingMergeTree

在空测试目录运行 `clickhouse local --path . --multiquery`，将下面整段 SQL 作为标准输入。为保留两个尚未合并的数据块，实验期间仅暂停新建测试表的合并。若中断，在清理前执行对应的 `SYSTEM START MERGES`。

```sql
CREATE TABLE order_changes (
    order_id UInt64, revision UInt32, amount Int32
) ENGINE = ReplacingMergeTree(revision) ORDER BY order_id;
SYSTEM STOP MERGES order_changes;
INSERT INTO order_changes VALUES (1,2,80),(2,1,50);
INSERT INTO order_changes VALUES (1,1,100);
SELECT SUM(amount) FROM order_changes;
SELECT SUM(amount) FROM order_changes FINAL;
SYSTEM START MERGES order_changes;
DROP TABLE order_changes;
```

第一次求和为 230，使用 `FINAL` 后为 130。这里的 `ORDER BY order_id` 定义替换键，`revision` 决定保留的版本。常规运行时后台合并会改变尚存的旧版本数量，因此普通求和没有固定的中间结果。参见 [ReplacingMergeTree](https://clickhouse.com/docs/reference/engines/table-engines/mergetree-family/replacingmergetree)。

## MatrixOne 的订单历史表

使用空闲测试库名。复合主键允许同一订单保留多个版本。查询按订单编号分组，按版本倒序选第一行。

```sql
CREATE DATABASE compare_revisions;
CREATE TABLE compare_revisions.order_changes (
    order_id BIGINT, revision INT, amount INT,
    PRIMARY KEY (order_id, revision)
);
INSERT INTO compare_revisions.order_changes VALUES (1,2,80),(2,1,50);
INSERT INTO compare_revisions.order_changes VALUES (1,1,100);
SELECT SUM(amount) FROM compare_revisions.order_changes;
SELECT SUM(amount)
FROM (
    SELECT amount, ROW_NUMBER() OVER (
        PARTITION BY order_id ORDER BY revision DESC
    ) AS rn
    FROM compare_revisions.order_changes
) AS ranked
WHERE rn = 1;
DROP DATABASE compare_revisions;
```

全部版本合计为 230，按最高版本合计为 130。若报表频繁查询当前订单，可在写入或刷新阶段维护当前状态表，保留历史表用于重算。用[订单分层示例](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Tutorial/layered-warehouse-orders.html)测量刷新开销和报表延迟。

## 选择保留策略

需要按版本追溯时，先确认哪些旧记录必须长期保留。ReplacingMergeTree 在合并时可淘汰旧版本，历史表则要安排保留和清理作业。将相同版本重复投递、同版本不同金额、最新版本为撤单加入验收。若撤单是一条新版本，先取最高版本再过滤撤单，避免旧订单重新出现。

用[四库订单对账](order-replay.md)核对撤单、重复投递和迟到更正，再替换成实际业务样本。
