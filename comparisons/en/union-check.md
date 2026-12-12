# Checking a filtered UNION ALL of constant rows

[Comparison guide](README.md) · [中文](../zh/union-check.md)

The [time-series lab](asof.md) uses small constant fixtures. Testing an alternative formulation exposed the following correctness issue on standalone MatrixOne v4.2.9 (`6c05e42`, Linux x86_64). Include this read-only case in release acceptance.

## What should the two amounts add up to?

```sql
WITH t AS (
    SELECT 1 AS id, 1 AS seen, 3 AS amount
    UNION ALL SELECT 2, 50, 6
)
SELECT SUM(amount) FROM t WHERE seen <= 70;
```

Both `seen` values, 1 and 50, pass the filter. The expected sum is `3 + 6 = 9`.

| Environment | Query result |
| --- | --- |
| MatrixOne v4.2.9 | Returned 5 without an error in three runs |
| PostgreSQL 17.12 | 9 |
| DuckDB 1.4.4 | 9 |

To isolate the discrepancy, replace the last line with `SELECT amount FROM t WHERE seen <= 70;`. This MatrixOne release returned the values 2 and 3. With `SELECT id, amount FROM t WHERE seen <= 70;` the same release returned error `20101` containing `set operation child projection width mismatch after remap`. Neither observation depends on row order.

## Cross-check with an independent formulation

```sql
SELECT SUM(amount)
FROM (VALUES ROW(1,1,3), ROW(2,50,6)) AS t(id,seen,amount)
WHERE seen <= 70;
```

This form returned 9 on the same MatrixOne instance. It applies to the constant fixture here. For queries on business tables, verify the rows from each branch and then the final aggregate. Pause downstream writes if the results disagree.

Related upstream reports [#30007](https://github.com/matrixorigin/matrixone/issues/30007) and [#29989](https://github.com/matrixorigin/matrixone/issues/29989) are closed. These observations apply to the tested release. On another build, record `SELECT VERSION(), git_version();` and repeat the checks.
