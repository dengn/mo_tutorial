# Reviewing data branches in MatrixOne and Dolt

[Comparison guide](README.md) · [中文](../zh/dolt.md)

> Use an isolated test environment. If a name already exists, stop and choose a fresh name. Only remove objects created for this run.

A correction changes the amount in row 1 from 10 to 15 and adds row 3. A reviewer wants to inspect the changes and confirm the original values are still visible on the base table before merging.

This experiment used a local Dolt 2.8.3 repository and standalone MatrixOne v4.2.9 (`6c05e42`). Dolt compares a committed table across two repository branches. MatrixOne branches a specific table within the database and persists the differences as an ordinary table. MatrixOne also supports database branches. See [Git for Data](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Overview/feature/git-for-data.html).

## Repository branches in Dolt

Start in a new empty directory. The identity settings apply only to this repository. Review the `dolt_diff` output before running `dolt merge work`. See [Dolt branches](https://www.dolthub.com/docs/concepts/dolt/git/branch/).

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

Before the merge, `main` still held `(1,10),(2,20)`. The `modified` row showed the previous and new amounts. A second row was marked `added`. With no concurrent changes on the main branch, the merge was a fast-forward.

## A table branch in MatrixOne

Choose an unused test database name. Inspect the results from `review` and `base` before executing `MERGE`. The last statement removes the test database, including the review table.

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

Before the merge, `base` still held `(1,10),(2,20)`. The review table returned `(work,UPDATE,1,15)` and `(work,INSERT,3,30)`. If you need the previous amount, check it against the base table by primary key before the merge and retain the reviewed version. Both systems returned `(1,15),(2,20),(3,30)` after the merge.

## Choose a review workflow

For changes spanning tables tracked by repository commit, evaluate how the team creates branches, commits and inspects history. For a queryable SQL review table, evaluate the table created by `OUTPUT AS` and its access controls. It captures differences at generation time. If either table changes after review, recompute the differences and check the conflict policy before merging. Also test concurrent edits to a single key, deletion, permissions and recovery. See [reviewing and merging branches](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Tutorial/cookbook/data-branch-review.html).
