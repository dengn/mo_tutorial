# DuckDB 和 MatrixOne 怎样读取新增了列的 Parquet 文件

[返回选型指南](README.md) · [English](../en/parquet-schema.md)

第二天订单文件多了一列 `channel_id`，同时交换了前两列的顺序。旧文件中的渠道未知。把它补成 0 会跟渠道 0 混在一起。这里统一保留 SQL `NULL`。

| 物理文件 | 列顺序 | 文件内的一行 |
| --- | --- | --- |
| `a.parquet` | order_id, amount | 1, 80 |
| `b.parquet` | amount, order_id, channel_id | 50, 2, 9 |

## 运行与验收

按[共用环境步骤](stage-copy.md)安装依赖，在仓库根目录执行。仅运行第一条命令可验证 DuckDB 部分。第二条命令还会执行 MatrixOne 的 Stage、外表与导入检查。

```bash
python comparisons/examples/lake/check.py
python comparisons/examples/lake/check.py --mo
```

[实验脚本](../examples/lake/check.py)的 `evolve_schema` 生成文件，`check_schema` 对比读取结果。观察 `DuckDB merged columns`、`MatrixOne shared columns` 和 `MatrixOne aligned`。以下结果在 DuckDB 1.4.4 和 MatrixOne v4.2.9 上复现。

| 读法 | 本次结果 |
| --- | --- |
| DuckDB `read_parquet` 并启用 `union_by_name=true` | `(1,80,NULL)`、`(2,50,9)` |
| MatrixOne 外表声明并查询全部三列 | 读到缺列的文件时报 `20301`，提示 `column channel_id not found` |
| MatrixOne 外表仅声明两列公共字段 | `(1,80)`、`(2,50)`，第二个文件中的列顺序变化未影响结果 |
| DuckDB 对齐后写出一份新 Parquet，再由 MatrixOne 导入三列 | `(1,80,NULL)`、`(2,50,9)` |

## 如何处理旧批次

报表只需要金额时，外表只声明两个公共字段即可。需要渠道时，用 DuckDB 按名字合并，显式投影目标列，再把结果写到原始文件匹配范围以外的位置。下面是对应的读取和加载语句，路径需替换为自己保留的文件。脚本会自动清理临时文件。

```sql
SELECT order_id, amount, channel_id
FROM read_parquet('/absolute/path/parts/*.parquet', union_by_name=true)
ORDER BY order_id;
```

脚本通过 PyArrow 把上一步结果保存为 `aligned.parquet`。在空的 MatrixOne 测试库中加载。

```sql
CREATE TABLE normalized (order_id BIGINT, amount BIGINT, channel_id BIGINT);
LOAD DATA INFILE {'filepath'='/absolute/path/aligned.parquet','format'='parquet'}
INTO TABLE normalized;
SELECT order_id, amount, channel_id FROM normalized ORDER BY order_id;
DROP TABLE normalized;
```

复跑时检查输入目录。若把上次生成的两行结果文件放进 `parts/*.parquet` 匹配范围，下一次会读到四行，合计变为 260。实验中将输出移到 `parts` 的上级目录后，连续两次重跑都得到两行、合计 130。

验收时同时检查订单主键、金额与空值。这里的期望是两行、合计 130、一行渠道为空。若将来发生重命名，先记录新旧字段映射。按名字合并会把新旧名字视为两列。另测同名字段的类型、精度和时间单位变化。

参见 [DuckDB Parquet 选项](https://duckdb.org/docs/1.4/data/parquet/overview.html)和 [MatrixOne 外表](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Reference/SQL-Reference/Data-Definition-Language/create-external-table.html)。如果目录属于 Iceberg 或 Delta Lake，先[确定有效快照](lake-snapshots.md)。
