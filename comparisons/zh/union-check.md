# 核对带过滤条件的 UNION ALL 常量样本

[返回选型指南](README.md) · [English](../en/union-check.md)

[时序对照实验](asof.md)使用的是小型常量样本。替换写法时，在 MatrixOne v4.2.9（`6c05e42`，Linux x86_64 单节点）复现了以下正确性问题。建议把这个只读案例纳入目标版本验收。

## 两条金额应该合计多少

```sql
WITH t AS (
    SELECT 1 AS id, 1 AS seen, 3 AS amount
    UNION ALL SELECT 2, 50, 6
)
SELECT SUM(amount) FROM t WHERE seen <= 70;
```

两行的 `seen` 分别为 1 和 50，都满足条件。预期为 `3 + 6 = 9`。

| 环境 | 上述查询的结果 |
| --- | --- |
| MatrixOne v4.2.9 | 三次执行均返回 5，没有报错 |
| PostgreSQL 17.12 | 9 |
| DuckDB 1.4.4 | 9 |

为定位差异，可以将最后一行改成 `SELECT amount FROM t WHERE seen <= 70;`。在该 MatrixOne 版本上观察到的值集合是 2、3。若改为 `SELECT id, amount FROM t WHERE seen <= 70;`，同一版本返回 `20101`，错误中含有 `set operation child projection width mismatch after remap`。行顺序不影响这两个判断。

## 用独立写法核对

```sql
SELECT SUM(amount)
FROM (VALUES ROW(1,1,3), ROW(2,50,6)) AS t(id,seen,amount)
WHERE seen <= 70;
```

该写法在同一 MatrixOne 实例上返回 9。它适用于这里的常量样本。对于业务表上的查询，先按行验证每个分支，再核对最终聚合。若结果异常，先暂停用该结果写入目标表。

相关上游记录 [#30007](https://github.com/matrixorigin/matrixone/issues/30007) 和 [#29989](https://github.com/matrixorigin/matrixone/issues/29989) 已关闭。本文只报告本次运行的发行版。部署其他构建时请记录 `SELECT VERSION(), git_version();` 的输出，并重新执行以上检查。
