# 撤单后，为什么 Iceberg 和 Delta Lake 的目录会多算 130？

[返回选型指南](README.md) · [English](../en/lake-snapshots.md)

订单 1 金额 80，订单 2 金额 50。源表删除订单 2 后，报表应只剩订单 1。读到 130 可能是读了旧版本。读到 210 则可能是把旧文件和新文件一起算了。

## 复现实验

先按[环境步骤](stage-copy.md)安装依赖。第一条命令在本机创建两个真实的湖表，第二条命令还通过 MatrixOne 外表和普通表检查结果。两个命令各自从空目录开始，快照 ID 会变化。

```bash
python comparisons/examples/lake/check.py
python comparisons/examples/lake/check.py --mo
```

| 读到的内容 | Iceberg | Delta Lake | 核对结果 |
| --- | --- | --- | --- |
| 删除前的表 | 追加后的快照 ID | 版本 0 | `(1,80)`、`(2,50)`，合计 130 |
| 删除后的表 | 删除提交后的快照 ID | 版本 1 | `(1,80)`，合计 80 |
| 此时数据目录内的全部 Parquet 文件 | 新旧文件均保留 | 新旧文件均保留 | `(1,80)` 出现两次，`(2,50)` 一次，合计 210 |
| 从指定新版本单独写出的结果文件 | `iceberg_current.parquet` | `delta_current.parquet` | DuckDB 和 MatrixOne 都只读到 `(1,80)` |

[实验代码](../examples/lake/check.py)使用 PyIceberg 0.11.1、SQLite Catalog、delta-rs 的 Python 包 deltalake 1.2.1 和 PyArrow 22.0.0。两个源表均在本地创建。这次删除重写了文件，测试目录保留原文件。其他写入器、删除文件、压缩合并和历史清理策略可能改变目录中的文件数及直接求和结果。

## 从同一版本取数

下面节选脚本中已有表对象的读取逻辑。Iceberg 使用表自己的快照 ID，Delta 使用表内版本号。两个标识各自归属于一张表。跨表对账还需约定共同的业务截止点。

```python
iceberg = table.scan(snapshot_id=after).to_arrow()
delta = DeltaTable(path, version=1).to_pyarrow_table()
```

导出前先固定版本，按表格式的读取规则应用删除和更新。校验键集合和金额后，将每个结果文件放在独立目录。将表名、源版本、字段定义、文件清单、校验值和生成时间一起交付。重试时使用同一版本，避免计算过程中移动到新的表头。

## 选择 MatrixOne 接入路径

- 需要直接查询 Iceberg 表时，评估 [REST Catalog 和原生 Iceberg 外表](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Tutorial/iceberg-orders-demo.html)。核对访问策略、读取模式、删除文件及目标发行版。本例未运行原生 Catalog。
- 下游只需要某次已核对的结果时，可先交付指定快照的 Parquet 文件。本例由 MatrixOne v4.2.9 和 DuckDB 1.4.4 分别扫描两种来源的文件，并把 Iceberg 的当前结果载入 MatrixOne 普通表。后续源表变更需要新一轮发布。
- 手工交付应保留前一批清单直到回退窗口结束。不要为消除重复而自行删除湖表目录里的旧文件。仍被历史版本引用的文件会影响历史读取。

参见 [PyIceberg API](https://py.iceberg.apache.org/api/)、[Iceberg 可靠性](https://iceberg.apache.org/docs/latest/reliability/)和 [Delta Lake 版本读取](https://docs.delta.io/delta-batch/)。
