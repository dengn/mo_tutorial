# MatrixOne 与 Dolt 的数据分支审查

[返回选型指南](README.md) · [English](../en/dolt.md)

> 在隔离的测试环境中执行。若创建对象时提示名称已存在，请停止并更换名称。清理步骤仅用于本次新建的对象。

一个数据修订任务需要把第 1 行的金额从 10 改为 15，再新增第 3 行。审阅人要先看差异，确认主表仍保留原值，再决定是否合并。

本例使用 Dolt 2.8.3 本地仓库和 MatrixOne v4.2.9（`6c05e42`，单节点）。Dolt 在同一仓库的两个分支间比较已提交的表。MatrixOne 在同一数据库中为指定表创建分支，并将差异存成普通表。MatrixOne 还支持数据库级分支，参见 [Git for Data](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Overview/feature/git-for-data.html)。

## Dolt 的仓库分支

在一个新的空目录执行。身份配置仅作用于该测试仓库。审核 `dolt_diff` 的输出后再执行 `dolt merge work`。参见 [Dolt 分支](https://www.dolthub.com/docs/concepts/dolt/git/branch/)。

```bash
dolt init --name 'Example' --email 'example@example.invalid' -b main
dolt config --local --add user.name 'Example'
dolt config --local --add user.email 'example@example.invalid'
dolt sql -q 'CREATE TABLE base(id INT PRIMARY KEY, amount INT);
INSERT INTO base VALUES(1,10),(2,20);'
dolt add base
dolt commit -m 'baseline'
dolt checkout -b work
dolt sql -q 'UPDATE base SET amount=15 WHERE id=1;
INSERT INTO base VALUES(3,30);'
dolt commit -am 'change rows'
dolt checkout main
dolt sql -q 'SELECT id,amount FROM base ORDER BY id;'
dolt sql -q "SELECT diff_type,from_id,to_id,from_amount,to_amount
FROM dolt_diff('main','work','base') ORDER BY to_id;"
dolt merge work
dolt sql -q 'SELECT id,amount FROM base ORDER BY id;'
```

`main` 合并前仍为 `(1,10),(2,20)`。差异中一行标为 `modified`，包含金额的前后值，另一行标为 `added`。本次主分支没有并发变更，合并为快进。

## MatrixOne 的表分支

使用空闲测试库名。检查 `review` 和 `base` 的查询结果，确认后再执行 `MERGE`。最后一条语句清理整个测试库，包括审查表。

```sql
CREATE DATABASE compare_branch;
CREATE TABLE compare_branch.base(id INT PRIMARY KEY, amount INT);
INSERT INTO compare_branch.base VALUES(1,10),(2,20);
DATA BRANCH CREATE TABLE compare_branch.work FROM compare_branch.base;
UPDATE compare_branch.work SET amount=15 WHERE id=1;
INSERT INTO compare_branch.work VALUES(3,30);
DATA BRANCH DIFF compare_branch.work AGAINST compare_branch.base
OUTPUT AS compare_branch.review;
SELECT __mo_diff_source,__mo_diff_flag,id,amount
FROM compare_branch.review ORDER BY id;
SELECT id,amount FROM compare_branch.base ORDER BY id;
DATA BRANCH MERGE compare_branch.work INTO compare_branch.base;
SELECT id,amount FROM compare_branch.base ORDER BY id;
DROP DATABASE compare_branch;
```

`base` 合并前仍为 `(1,10),(2,20)`。本次 `review` 返回 `(work,UPDATE,1,15)` 和 `(work,INSERT,3,30)`。需要保留变更前的金额时，在合并前按主键与基表核对，并保存审查时的版本。两端合并后的结果均为 `(1,15),(2,20),(3,30)`。

## 选择审查流程

需要按仓库提交追踪多表改动时，检查团队如何创建分支、提交和查看历史。需要在 SQL 中向审阅人提供一张可查询的差异表时，评估 `OUTPUT AS` 生成的表及其访问控制。差异表保存生成时的结果。若审查后主表或工作表再次变更，合并前重新计算差异并核对冲突策略。另测同键并发修改、删除、权限和恢复。参见[分支审查与合并](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Tutorial/cookbook/data-branch-review.html)。
