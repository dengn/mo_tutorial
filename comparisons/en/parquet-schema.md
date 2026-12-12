# Reading a new Parquet column with DuckDB and MatrixOne

[Comparison guide](README.md) · [中文](../zh/parquet-schema.md)

The next delivery adds `channel_id` and swaps the first two fields. The earlier order has an unknown channel. Preserve SQL `NULL` so that it remains distinguishable from channel 0.

| Physical file | Field order | Row on disk |
| --- | --- | --- |
| `a.parquet` | order_id, amount | 1, 80 |
| `b.parquet` | amount, order_id, channel_id | 50, 2, 9 |

## Run and verify

Use the [shared setup](stage-copy.md) and run from the repository root. The first command is sufficient for the DuckDB part. The second includes MatrixOne stage, external table and load checks.

```bash
python comparisons/examples/lake/check.py
python comparisons/examples/lake/check.py --mo
```

In the [script](../examples/lake/check.py), `evolve_schema` creates the files and `check_schema` compares the reads. Look for `DuckDB merged columns`, `MatrixOne shared columns` and `MatrixOne aligned`. The results below were reproduced with DuckDB 1.4.4 and MatrixOne v4.2.9.

| Read path | Observed result |
| --- | --- |
| DuckDB `read_parquet` with `union_by_name=true` | `(1,80,NULL)` and `(2,50,9)` |
| MatrixOne external table declaring and reading all three columns | Error `20301` with `column channel_id not found` on the older file |
| MatrixOne external table declaring the two shared fields only | `(1,80)` and `(2,50)`, including the reordered fields in the second file |
| Align in DuckDB, write one new Parquet file and load three columns into MatrixOne | `(1,80,NULL)` and `(2,50,9)` |

## Handle older batches

If the report only requires amounts, declare the two common fields. To include the channel, combine files by name in DuckDB, explicitly select the target fields and write outside the input glob. For a manual run, substitute your own persistent paths below. The script cleans up its temporary files.

```sql
SELECT order_id, amount, channel_id
FROM read_parquet('/absolute/path/parts/*.parquet', union_by_name=true)
ORDER BY order_id;
```

The script saves those results to `aligned.parquet` with PyArrow. Load it into an empty MatrixOne test database.

```sql
CREATE TABLE normalized (order_id BIGINT, amount BIGINT, channel_id BIGINT);
LOAD DATA INFILE {'filepath'='/absolute/path/aligned.parquet','format'='parquet'}
INTO TABLE normalized;
SELECT order_id, amount, channel_id FROM normalized ORDER BY order_id;
DROP TABLE normalized;
```

Check the input directory before a rerun. Leaving the previous two-row result inside the `parts/*.parquet` glob produced four rows totaling 260 on the next run. After moving the output to the parent of `parts`, two consecutive runs each returned two rows totaling 130.

Check keys, amounts and nulls together. Expect two rows, a total of 130 and one unknown channel. For a rename, map the old name to the new one first. A name-based union treats different names as distinct columns. Test changes to types, precision and timestamp units separately.

See [DuckDB Parquet options](https://duckdb.org/docs/1.4/data/parquet/overview.html) and [MatrixOne external tables](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Reference/SQL-Reference/Data-Definition-Language/create-external-table.html). For an Iceberg or Delta Lake directory, [select a snapshot first](lake-snapshots.md).
