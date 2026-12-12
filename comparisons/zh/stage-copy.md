# 从 Snowflake COPY 到 MatrixOne Stage，重复导入同一文件会怎样？

[返回选型指南](README.md) · [English](../en/stage-copy.md)

一份 [orders.csv](../examples/lake/orders.csv) 有两笔订单，金额为 80 和 50。导入成功后客户端断线，操作员又执行了一次导入。怎样保证报表仍是两笔、合计 130？

| 检查点 | Snowflake 命名内部 Stage | MatrixOne v4.2.9 本地 Stage |
| --- | --- | --- |
| 文件在哪里 | 客户端用 `PUT` 将本机文件上传到内部 Stage | 创建映射时指定服务端可读的目录。创建 Stage 不传输文件 |
| 加载入口 | `COPY INTO ... FROM @stage` | `LOAD DATA INFILE 'stage://...'` |
| 立即重跑 | 按官方说明，同一目标表有有效加载记录、文件未变且未强制重载时应跳过 | 本次无主键暂存表从 2 行增到 4 行，合计从 130 增到 260 |
| 验证范围 | 官方资料与待运行脚本 | 本地单节点实测，另验证了两次完整替换后的结果 |

## 复跑 MatrixOne 实验

在仓库根目录用 Bash 和 Python 3.12 准备虚拟环境。第一条 Python 实验命令只运行本地湖表和 DuckDB 部分。

```bash
python3.12 -m venv .venv-lake
. .venv-lake/bin/activate
python -m pip install -r comparisons/examples/lake/requirements.txt
python comparisons/examples/lake/check.py
```

再启动一个独立的 MatrixOne v4.2.9 测试实例。调整下列端口和账号，密码由终端提示输入，也可从已配置的 `MO_PASSWORD` 读取。脚本只连接 `127.0.0.1`。服务进程需能按相同绝对路径读取 Python 创建的临时目录，建议同一台机器上使用同一个系统用户。容器部署要用同路径共享挂载并将 `TMPDIR` 设为该目录。

```bash
export MO_USER=root
export MO_PORT=6001
python comparisons/examples/lake/check.py --mo
```

服务端文件操作需要在 `sys` 账户中激活 `moadmin`。此处仅用于隔离测试。脚本随机生成数据库和 Stage 名，退出时清理本次对象和临时文件。异常中断后按日志中的实际名称核对再清理。参见[服务端文件权限](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Security/role-priviledge-management/sql-file-access.html)。

[脚本的 stage_replay 函数](../examples/lake/check.py)先让同一文件加载两次，再演示单写入者如何发布完整批次。检查输出中的 `first load`、`repeated load` 和 `published 2`。最后一项应为 `[(1, 80), (2, 50)]`。

1. 每次重新装载前清空本次实验专用的暂存表。读取整批，核对主键和值。
2. 在一个事务中删除发布表的旧内容，再从已校验的暂存表写入完整数据并提交。两次发布都得到两行。
3. 这只适用于完整替换的小表。增量任务应按业务键和版本处理变更，记录批次标识、输入校验值及已发布状态。提交结果未知时，先查询状态再重试。并行写入者还需协调同一批次的归属。

## 只用 SQL 核对 MatrixOne 的重放行为

也可以跳过 Python，在隔离实例的同一会话中逐条执行下面的语句。先把 Stage 地址替换为服务端可见的 [CSV 所在目录](../examples/lake/orders.csv)，末尾保留斜杠。使用空闲的库名和 Stage 名，任何创建失败都应停止。最后两条语句清理本次 Stage 映射和测试库，源 CSV 继续保留。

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

两次应分别返回 `2, 130` 和 `4, 260`。这个实验有意使用无主键暂存表，展示直接追加的后果。上面的完整替换实验使用另一张带主键的发布表。

## 在 Snowflake 对照

下面的命令依据产品手册编写，尚未连接 Snowflake 执行。在有计算仓库和建表、建 Stage 权限的空测试 schema 内，使用支持 `PUT` 的客户端，在同一会话执行。把文件路径换成本机绝对路径。使用未占用的名称，建表或建 Stage 失败后停止。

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

预期两次查询都返回 `2, 130`。保存两次 COPY 的输出和查询 ID。加载元数据存在有效期，Snowflake 文档给出的期限是 64 天。旧文件状态不确定时要按加载规则判断。`FORCE=TRUE` 可要求重载。文件级跳过也无法识别另一个文件内的重复订单。

参见 [PUT](https://docs.snowflake.com/en/sql-reference/sql/put)、[COPY INTO](https://docs.snowflake.com/en/sql-reference/sql/copy-into-table)和[加载元数据](https://docs.snowflake.com/en/user-guide/data-load-considerations-load)。如果数据来自多个 Parquet 批次，继续检查[字段变更](parquet-schema.md)。
