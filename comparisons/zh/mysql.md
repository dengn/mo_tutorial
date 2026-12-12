# 从 MySQL 迁移到 MatrixOne 前的四项检查

[返回选型指南](README.md) · [English](../en/mysql.md)

> 在隔离的测试环境中执行。若创建对象时提示名称已存在，请停止并更换名称。清理步骤仅用于本次新建的对象。

库存应用可能依赖同一事务内两次读取的结果，也可能依赖数据库拒绝超出范围的数量。即使应用能用原驱动登录，下面四个差异也会影响业务结果。

对照环境为 Linux x86_64，MySQL Community Server 8.0.46（InnoDB）和 MatrixOne v4.2.9（`6c05e42`，单节点，随包启动配置），使用 PyMySQL 1.2.4。两端均开启自动提交，测试会话使用各自默认的事务设置。结果限于这些配置。

## 先明确部署方式

本例对照 MySQL InnoDB 单实例。若已经使用只读副本、分库中间件或托管服务，应保留现网拓扑作为另一组基线。下面的判断依据产品文档。

| 部署 | 接入与存储 | 需要重测的行为 |
| --- | --- | --- |
| MySQL 单实例 | 读写连接同一个数据库实例。 | 分析查询与热点更新并发时的锁等待、缓存和尾延迟。 |
| Amazon Aurora 常规集群 | 主实例处理写入，读副本共享集群卷。 | 读写端点选择、写后读和切换时连接恢复。 |
| MatrixOne 分布式部署 | 应用连接计算节点（CN），事务节点处理事务，日志和对象存储承担持久化职责。 | 计算节点路由、跨节点可见性、重连与提交结果核对。 |

参见 [Aurora 集群架构](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Aurora.Overview.html)、[MatrixOne 架构](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Overview/architecture/matrixone-architecture-design.html)和[跨节点实验](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Tutorial/kernel-cross-cn-lab.html)。

## 事务中第二次读到哪个库存值

在两个系统上分别开两个连接 A、B。每组连接指向同一实例。选用空闲的测试库名，在 A 中初始化。

```sql
CREATE DATABASE mo_compare_inventory;
USE mo_compare_inventory;
CREATE TABLE inventory (id INT PRIMARY KEY, qty INT NOT NULL);
INSERT INTO inventory VALUES (1, 10);
SELECT VERSION(), @@transaction_isolation, @@autocommit;
```

在 B 中执行 `USE mo_compare_inventory;`。按行交替执行，等上一行返回再继续。

| 顺序 | 连接 | SQL |
| --- | --- | --- |
| 1 | A | `START TRANSACTION;` |
| 2 | A | `SELECT qty FROM inventory WHERE id = 1;` |
| 3 | B | `START TRANSACTION;` |
| 4 | B | `UPDATE inventory SET qty = 8 WHERE id = 1;` |
| 5 | B | `COMMIT;` |
| 6 | A | `SELECT qty FROM inventory WHERE id = 1;` |
| 7 | A | `COMMIT;` |
| 8 | A | `SELECT qty FROM inventory WHERE id = 1;` |

| A 读到的库存 | 第 2 步 | 第 6 步 | 第 8 步 |
| --- | --- | --- | --- |
| MySQL InnoDB | 10 | 10 | 8 |
| MatrixOne | 10 | 8 | 8 |

两端的 `@@transaction_isolation` 都显示 `REPEATABLE-READ`。本例使用普通读取。InnoDB 在该隔离级别复用首次一致性读的快照。MatrixOne 的实际可见性取决于运行时事务模式，实验中第二次读取已看见 B 的提交。若应用依据第一次读取决定扣减数量，应再用两个并发写入者验证条件更新、受影响行数和重试后的库存。参见 [InnoDB 隔离级别](https://dev.mysql.com/doc/refman/8.0/en/innodb-transaction-isolation-levels.html)和 [MatrixOne 事务模式](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Develop/Transactions/matrixone-transaction-overview/isolation-level.html)。

## 建表后回滚会保留哪些修改

继续在 A 执行。开始前库存应为 8。

```sql
START TRANSACTION;
UPDATE inventory SET qty = 6 WHERE id = 1;
CREATE TABLE batch_log (id INT PRIMARY KEY);
ROLLBACK;
SELECT qty FROM inventory WHERE id = 1;
SHOW TABLES LIKE 'batch_log';
```

MySQL 返回 6，且 `batch_log` 存在。普通 `CREATE TABLE` 在执行前隐式提交。MatrixOne 返回 8，且查不到新表。检查升级脚本中穿插 DML 和 DDL 的位置，给每种 DDL 单独设计失败恢复步骤。参见 [MySQL 隐式提交规则](https://dev.mysql.com/doc/refman/8.0/en/implicit-commit.html)和 [MatrixOne 兼容性](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Overview/feature/mysql-compatibility.html)。

## 大小写不同的客户编码会命中几行

```sql
CREATE TABLE customer (
    id INT PRIMARY KEY,
    code VARCHAR(20) COLLATE utf8mb4_0900_ai_ci
);
INSERT INTO customer VALUES (1,'Alpha'), (2,'alpha'), (3,'ALPHA');
SELECT id FROM customer WHERE code = 'alpha' ORDER BY id;
SELECT COUNT(DISTINCT code) FROM customer;
```

MySQL 命中 1、2、3，去重计数为 1。MatrixOne 命中 2，去重计数为 3。迁移前按业务规则确定规范化方式，并核对查找、唯一键冲突和关联结果。参见 [MySQL 排序规则命名](https://dev.mysql.com/doc/refman/8.0/en/charset-collation-names.html)和 [MatrixOne 排序规则](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Reference/SQL-Reference/Other/SHOW-Statements/show-collation.html)。

## 超出 MEDIUMINT 范围时如何处理

MySQL 有符号 `MEDIUMINT` 的上限为 8388607。用 `SELECT @@SESSION.sql_mode;` 确认开启严格模式。本例两端都含有 `STRICT_TRANS_TABLES`。按语句执行，出现预期错误后继续查询。

```sql
CREATE TABLE quantities (id INT PRIMARY KEY, qty MEDIUMINT);
INSERT INTO quantities VALUES (1, 8388608);
SELECT * FROM quantities;
```

MySQL 返回错误 `1264`，表为空。MatrixOne 按 `INT` 表示该列，写入后读到 `8388608`。若该边界属于业务规则，在写入路径显式校验，并将最大合法值与第一个越界值加入测试。参见 [MySQL 整数范围](https://dev.mysql.com/doc/refman/8.0/en/integer-types.html)和 [MatrixOne 数据类型](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Reference/Data-Types/data-types.html)。

完成实验后关闭 B，在 A 执行 `DROP DATABASE mo_compare_inventory;` 清理本次创建的测试库。

## 确定迁移范围

- 核心查询和事务通过验证后，按[迁移实验](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Tutorial/mysql-migration-lab.html)核对全量、增量和切换。若主要需求是分担报表，先保留 MySQL 写入，测试 MySQL → Flink CDC → MatrixOne 的延迟和断点恢复。
- MatrixOne v4.2.9 的原生 `CREATE CDC` 以 MatrixOne 为源，可同步到 MySQL 或 MatrixOne。MySQL 入站复制需要对应的源日志读取器。参见 [CDC 概览](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Maintain/cdc/cdc-overview.html)和[方向与恢复验证](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Tutorial/production-cdc-validation.html)。
- 依赖触发器、存储过程或 MySQL EVENT 的应用需要评估改写成本。MatrixOne 支持 [SQL 与 Starlark 存储过程](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Overview/feature/stored-procedures.html)和[原生 SQL Task](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Overview/feature/sql-tasks.html)。定时作业的触发时点与事务内触发器不同。还需分别验证驱动、元数据和[图形客户端](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Develop/connect-mo/database-client-workflows.html)的实际操作。
