# Why scanning Iceberg and Delta Lake directories overcounts sales by 130

[Comparison guide](README.md) · [中文](../zh/lake-snapshots.md)

Order 1 is worth 80 and order 2 is worth 50. After deleting order 2, a report should show only order 1. A total of 130 may indicate an old version. A total of 210 can result from reading old and new files together.

## Reproduce the discrepancy

Install the [shared dependencies](stage-copy.md). The first command creates two real lake tables locally. The second also checks external and ordinary tables in MatrixOne. Each invocation starts in a fresh directory and generates new snapshot IDs.

```bash
python comparisons/examples/lake/check.py
python comparisons/examples/lake/check.py --mo
```

| Read | Iceberg | Delta Lake | Result |
| --- | --- | --- | --- |
| Before deletion | Snapshot ID after append | Version 0 | `(1,80)` and `(2,50)`, total 130 |
| After deletion | Snapshot ID after delete commit | Version 1 | `(1,80)`, total 80 |
| All Parquet files in the data directory at this point | Old and new files retained | Old and new files retained | Two copies of `(1,80)` and one `(2,50)`, total 210 |
| Result materialized from the selected new version | `iceberg_current.parquet` | `delta_current.parquet` | Both DuckDB and MatrixOne return only `(1,80)` |

The [lab](../examples/lake/check.py) uses PyIceberg 0.11.1 with a SQLite catalog, the delta-rs Python package deltalake 1.2.1 and PyArrow 22.0.0. Both tables are local. In this run, deletion rewrote data and retained the old files. Other writers, delete files, compaction and history retention policies can change both the file count and the raw sum.

## Read a fixed version

This excerpt uses the table objects prepared by the script. Iceberg accepts a snapshot ID and Delta accepts a version number. Both are table-specific. Reconciliation across tables still needs a common business cutoff.

```python
iceberg = table.scan(snapshot_id=after).to_arrow()
delta = DeltaTable(path, version=1).to_pyarrow_table()
```

Pin the version before export and let the table reader apply deletes and updates. Validate the keys and total. Publish each result separately from the table directory along with the table name, source version, schema, file list, checksums and generation time. Reuse the pinned version on retries so the input cannot drift during calculation.

## Choose a MatrixOne path

- For direct Iceberg queries, evaluate the [REST catalog and native Iceberg external table](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Tutorial/iceberg-orders-demo.html). Check access policies, read mode, delete files and the target release. This lab did not run a native catalog.
- For a verified result at a cutoff, publish Parquet from the selected snapshot. The lab scans files from both sources with MatrixOne v4.2.9 and DuckDB 1.4.4 and loads the current Iceberg result into an ordinary MatrixOne table. Later source changes require another publication.
- Keep the previous manifest until the rollback window closes. Avoid manually deleting old lake files to remove duplicates. Historical snapshots can still reference them.

See the [PyIceberg API](https://py.iceberg.apache.org/api/), [Iceberg reliability](https://iceberg.apache.org/docs/latest/reliability/) and [Delta Lake version reads](https://docs.delta.io/delta-batch/).
