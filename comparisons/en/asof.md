# Matching calibration history to readings in MatrixOne, DuckDB and PostgreSQL

[Comparison guide](README.md) · [中文](../zh/asof.md)

A device records a sample at second 19. A calibration effective from second 10 receives a correction at second 25. Replaying with information available at second 22 should return 100. Recomputing at second 40 should return 105. A separate calibration effective at second 20 cannot apply to this reading.

## Three ways to match

Each file is a complete, read-only fixture. Paste the corresponding file into your SQL client. Run with `known_s <= 40`, then change that condition to `known_s <= 22` and run again. The report uses a single cutoff for calibration history. Every reading predates both cutoffs.

| Runnable query | Selection rule | What to examine at scale |
| --- | --- | --- |
| [MatrixOne v4.2.9](../examples/asof/matrixone.sql) | Filter known revisions, left join on device and effective time, then rank per reading with `ROW_NUMBER` | One reading can initially match many rows. Inspect intermediate size and window sorting |
| [DuckDB 1.4.4](../examples/asof/duckdb.sql) | Resolve the highest known revision per device and effective time before `ASOF LEFT JOIN` | Keep unmatched left rows and resolve right-side ties in advance |
| [PostgreSQL 17.12](../examples/asof/postgres.sql) | `LEFT JOIN LATERAL` orders by effective time and revision for each reading and takes one row | Check rows scanned per lookup and loop counts in the plan |

All three were executed. `sample_s` is the sample time, `valid_s` is the effective time and `known_s` is when the system received a revision. Each `revision` is unique within its device and effective time. The fixture uses integer seconds. Align time zones and precision in real data.

## Automated check

Follow the [shared setup](stage-copy.md) or install just `duckdb==1.4.4` and `PyMySQL==1.2.4` on Python 3.12. The [checker](../examples/asof/check.py) runs only DuckDB by default. The second command adds both other engines. Each flag also works separately. MatrixOne uses local `MO_USER` and `MO_PORT` settings. PostgreSQL uses `psql` and its standard connection settings for your test database. The checker compares all rows at both cutoffs on each selected engine.

```bash
python comparisons/examples/asof/check.py
python comparisons/examples/asof/check.py --mo --postgres
```

## Verify both runs

| Reading | Device | Sample second | Cutoff 22 | Cutoff 40 | Check |
| --- | --- | ---: | ---: | ---: | --- |
| 101 | 1 | 9 | NULL | NULL | Before the first calibration |
| 102 | 1 | 10 | 100 | 105 | Exact effective boundary |
| 103 | 1 | 19 | 100 | 105 | Late correction |
| 104 | 1 | 20 | 110 | 110 | More recent effective time takes precedence |
| 105 | 2 | 19 | 200 | 200 | Device isolation |
| 106 | 3 | 19 | NULL | NULL | No history for this device |
| 107 | 1 | 19 | 100 | 105 | Same time as 103, both readings retained |

Neither run should show 999, which arrived at second 50. Selecting the final revision before filtering by cutoff can hide a valid earlier revision. Partitioning by the unique `reading_id` preserves two readings from the same second.

Individual online decisions may require a separate information cutoff per sample. In that case, evaluate visibility per row. The two report-wide cutoffs here are for replaying whole reports. See [DuckDB ASOF](https://duckdb.org/docs/1.4/guides/sql_features/asof_join.html), [PostgreSQL LATERAL](https://www.postgresql.org/docs/17/queries-table-expressions.html) and the [MatrixOne constant fixture check](union-check.md).
