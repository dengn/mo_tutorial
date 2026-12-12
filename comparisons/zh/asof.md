# 按采样时刻匹配校准值，比较 MatrixOne、DuckDB 和 PostgreSQL

[返回选型指南](README.md) · [English](../en/asof.md)

一条设备读数在第 19 秒采集。校准值从第 10 秒起有效，但第 25 秒才收到更正。用第 22 秒已有的信息回放，应该取 100。用第 40 秒已有的信息重算，应该取 105。从第 20 秒生效的另一条校准值不适用于本次读数。

## 三种写法

每个文件都含完整的只读样本。把对应文件粘贴到 SQL 客户端运行。先用默认的 `known_s <= 40`，再将该条件改成 `known_s <= 22` 重跑。截止时间统一作用于校准历史，所有读数均在两个截止时间之前。

| 可运行的 SQL | 决定匹配行的方式 | 真实数据上要关注 |
| --- | --- | --- |
| [MatrixOne v4.2.9](../examples/asof/matrixone.sql) | 先过滤可知版本，按设备和生效时间左连接，再为每条读数做 `ROW_NUMBER` 排序 | 一条读数可能先匹配大量历史行。检查中间行数和窗口排序开销 |
| [DuckDB 1.4.4](../examples/asof/duckdb.sql) | 同设备、同一生效时刻先取最高修订号，再做 `ASOF LEFT JOIN` | 保留未匹配的左行，先消除右表同一时点的并列候选 |
| [PostgreSQL 17.12](../examples/asof/postgres.sql) | `LEFT JOIN LATERAL` 针对每条读数按时间与修订号倒序取一行 | 查看执行计划中每次查找的扫描量和循环次数 |

三端均已运行。`sample_s` 表示采样时间，`valid_s` 表示校准生效时间，`known_s` 表示系统收到该版本的时间。对同一设备和生效时刻，本例的 `revision` 唯一。测试数据使用整数秒，生产环境还需对齐时区和时间精度。

## 自动核对

按[环境说明](stage-copy.md)安装依赖，或在 Python 3.12 环境中只安装 `duckdb==1.4.4` 和 `PyMySQL==1.2.4`。[检查脚本](../examples/asof/check.py)默认只运行 DuckDB。第二条命令会额外运行另外两端，也可单独选择一个参数。MatrixOne 使用本机的 `MO_USER` 和 `MO_PORT`，PostgreSQL 使用 `psql` 和目标测试库的标准连接配置。脚本对每个引擎分别比较两个截止时间的全部行。

```bash
python comparisons/examples/asof/check.py
python comparisons/examples/asof/check.py --mo --postgres
```

## 两次运行的核对表

| 读数 ID | 设备 | 采样秒 | 截止 22 秒 | 截止 40 秒 | 检查点 |
| --- | --- | ---: | ---: | ---: | --- |
| 101 | 1 | 9 | NULL | NULL | 早于首条校准 |
| 102 | 1 | 10 | 100 | 105 | 等于生效边界 |
| 103 | 1 | 19 | 100 | 105 | 迟到的修订 |
| 104 | 1 | 20 | 110 | 110 | 较新的生效时刻优先 |
| 105 | 2 | 19 | 200 | 200 | 不跨设备匹配 |
| 106 | 3 | 19 | NULL | NULL | 设备没有历史记录 |
| 107 | 1 | 19 | 100 | 105 | 与 103 同时采样，仍保留两条读数 |

两次均不应出现第 50 秒才收到的值 999。若先选择最终修订再过滤截止时间，可能丢掉本应可见的旧版本。窗口分组使用唯一的 `reading_id`，避免合并同一秒的两条记录。

在逐条在线决策中，每条样本可能有自己的信息截止时间。此时还需要按行判断可知性。这里的两个统一截止时间适用于回放整份报表。另见 [DuckDB ASOF](https://duckdb.org/docs/1.4/guides/sql_features/asof_join.html)、[PostgreSQL LATERAL](https://www.postgresql.org/docs/17/queries-table-expressions.html)及 [MatrixOne 常量样本的版本检查](union-check.md)。
