# 用 Snowflake Time Travel 与 MatrixOne 快照复核撤单

[返回选型指南](README.md) · [English](../en/time-travel.md)

复核人员想看到撤单前的两笔订单，还要试算一笔金额更正。线上订单已完成撤单，不能因为试算而恢复旧订单。这里把查询历史和修改副本分成两步。

| 核对项 | MatrixOne v4.2.9 单节点实测 | Snowflake 官方文档给出的路径 |
| --- | --- | --- |
| 确定历史位置 | 删除前创建命名表快照 | 在可查询的保留期内，指定删除语句的查询 ID 和 `BEFORE` |
| 只查历史 | 在源表后指定 `{SNAPSHOT = ...}` | 在源表后指定 `BEFORE (STATEMENT => ...)` |
| 写入试算 | 从该快照克隆一张表，更新克隆表 | 从同一历史位置克隆一张表，再修改该表 |

## 在 MatrixOne 执行

使用隔离测试实例。先确认库名和快照名未被占用。所有步骤在同一会话按顺序执行，任何创建失败都应停止。最后两条清理语句会删除本次快照和整个测试库。

```sql
CREATE DATABASE cmp_time_travel;
USE cmp_time_travel;
CREATE TABLE orders (order_id BIGINT PRIMARY KEY, amount BIGINT);
INSERT INTO orders VALUES (1,80),(2,50);
CREATE SNAPSHOT cmp_before_cancel FOR TABLE cmp_time_travel orders;
DELETE FROM orders WHERE order_id = 2;
SELECT SUM(amount) FROM orders;
SELECT SUM(amount) FROM orders {SNAPSHOT = 'cmp_before_cancel'};
CREATE TABLE cmp_time_travel.trial CLONE cmp_time_travel.orders {SNAPSHOT = 'cmp_before_cancel'};
UPDATE trial SET amount = 70 WHERE order_id = 1;
SELECT SUM(amount) FROM trial;
SELECT SUM(amount) FROM orders;
DROP SNAPSHOT cmp_before_cancel;
DROP DATABASE cmp_time_travel;
```

四次查询依次返回 `80、130、120、80`。当前表只剩 80。删除前的快照为 80 加 50。试算表把 80 调成了 70，因此总额为 120。再次查询当前表仍为 80。参见[表快照](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Reference/SQL-Reference/Data-Definition-Language/create-snapshot.html)与[克隆语法](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Reference/SQL-Reference/Data-Definition-Language/create-clone.html)。

## 在 Snowflake 对照

下面是依据 [Time Travel](https://docs.snowflake.com/en/user-guide/data-time-travel) 和 [CREATE CLONE](https://docs.snowflake.com/en/sql-reference/sql/create-clone) 编写的待验证脚本。尚未在 Snowflake 账户运行。使用启用了历史保留的空测试 schema，选择计算仓库并使用自动提交。先运行第一段，从查询历史中复制这条 `DELETE` 的查询 ID。

```sql
CREATE TABLE cmp_tt_orders (order_id NUMBER, amount NUMBER);
INSERT INTO cmp_tt_orders VALUES (1,80),(2,50);
DELETE FROM cmp_tt_orders WHERE order_id = 2;
```

两处 `<delete_query_id>` 都要替换为同一个 ID。以下预期值为 80、130、120 和 80。检查完成后只清理本次新建的两张表。

```sql
SELECT SUM(amount) FROM cmp_tt_orders;
SELECT SUM(amount) FROM cmp_tt_orders BEFORE (STATEMENT => '<delete_query_id>');
CREATE TABLE cmp_tt_trial CLONE cmp_tt_orders BEFORE (STATEMENT => '<delete_query_id>');
UPDATE cmp_tt_trial SET amount = 70 WHERE order_id = 1;
SELECT SUM(amount) FROM cmp_tt_trial;
SELECT SUM(amount) FROM cmp_tt_orders;
DROP TABLE cmp_tt_trial;
DROP TABLE cmp_tt_orders;
```

## 迁移前确认

这个 MatrixOne 方案要求在变更前保留命名快照。若团队经常在误操作后才开始调查，应单独演练现有恢复点能否覆盖事故时刻。还要核对副本访问权限、保留期限和额外存储。需要把修订合入源表时，先审查并发修改，参见[数据分支对照](dolt.md)。跨站故障另做[恢复演练](recovery.md)。
