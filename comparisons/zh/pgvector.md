# MatrixOne 与 PostgreSQL + pgvector 的过滤检索

[返回选型指南](README.md) · [English](../en/pgvector.md)

> 在隔离的测试环境中执行。若创建对象时提示名称已存在，请停止并更换名称。清理步骤仅用于本次新建的对象。

知识库按团队筛选文档，取距离查询向量最近的两条。全局最近的文档属于其他团队。先检索全局前两条再丢弃不匹配行，会漏掉一个合格候选。

使用 PostgreSQL 17.12 + pgvector 0.8.0 和 MatrixOne v4.2.9（`6c05e42`，单节点）。在隔离环境中使用空闲表名和库名，开启自动提交。两端都用三维单精度向量和欧氏距离。距离相同时按文档 ID 排序。先做无向量索引的精确查询。

## PostgreSQL + pgvector

在已启用 `vector` 扩展的测试库中执行。`<->` 表示欧氏距离。参见 [pgvector 0.8.0](https://github.com/pgvector/pgvector/blob/v0.8.0/README.md)。

```sql
CREATE TABLE compare_team_docs (
    id INT PRIMARY KEY, team_id INT, embedding vector(3)
);
INSERT INTO compare_team_docs VALUES
    (1,10,'[0,0,0]'), (2,20,'[1,0,0]'),
    (3,20,'[2,0,0]'), (4,20,'[3,0,0]');
SELECT id FROM compare_team_docs WHERE team_id = 20
ORDER BY embedding <-> '[0,0,0]', id LIMIT 2;
UPDATE compare_team_docs SET embedding = '[0.5,0,0]' WHERE id = 4;
SELECT id FROM compare_team_docs WHERE team_id = 20
ORDER BY embedding <-> '[0,0,0]', id LIMIT 2;
DELETE FROM compare_team_docs WHERE id = 2;
SELECT id FROM compare_team_docs WHERE team_id = 20
ORDER BY embedding <-> '[0,0,0]', id LIMIT 2;
DROP TABLE compare_team_docs;
```

## MatrixOne

使用 `VECF32` 存储向量，`L2_DISTANCE` 计算欧氏距离。参见[向量检索](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Develop/Vector/vector_search.html)。

```sql
CREATE DATABASE compare_vectors;
CREATE TABLE compare_vectors.docs (
    id INT PRIMARY KEY, team_id INT, embedding VECF32(3)
);
INSERT INTO compare_vectors.docs VALUES
    (1,10,'[0,0,0]'), (2,20,'[1,0,0]'),
    (3,20,'[2,0,0]'), (4,20,'[3,0,0]');
SELECT id FROM compare_vectors.docs WHERE team_id = 20
ORDER BY L2_DISTANCE(embedding, '[0,0,0]'), id LIMIT 2;
UPDATE compare_vectors.docs SET embedding = '[0.5,0,0]' WHERE id = 4;
SELECT id FROM compare_vectors.docs WHERE team_id = 20
ORDER BY L2_DISTANCE(embedding, '[0,0,0]'), id LIMIT 2;
DELETE FROM compare_vectors.docs WHERE id = 2;
SELECT id FROM compare_vectors.docs WHERE team_id = 20
ORDER BY L2_DISTANCE(embedding, '[0,0,0]'), id LIMIT 2;
DROP DATABASE compare_vectors;
```

## 比较候选集合

| 查询时点 | PostgreSQL + pgvector 返回的 ID | MatrixOne 返回的 ID |
| --- | --- | --- |
| 初始数据 | 2, 3 | 2, 3 |
| 文档 4 的距离缩短至 0.5 | 4, 2 | 4, 2 |
| 删除文档 2 后 | 4, 3 | 4, 3 |

两端的结果均排除了文档 1。本例只检查查询过滤条件。生产环境还应以不同身份验证数据访问权限。

## 如何评估近似索引

在真实数据上保存每个请求的精确结果，再对同一快照建索引并检查执行计划。按团队大小和过滤选择率分组，记录延迟、返回不足 K 条的次数、更新和删除的可见延迟。对合格候选非空的请求，用命中精确前 K 名的数量除以精确结果条数，计算召回率。合格候选为空时单独验证空结果。

已有 PostgreSQL 应用可以先用现有表和扩展建立基线。评估把检索、业务表关联与分析放在 MatrixOne 时，加入并发更新和实际 JOIN，比较相同召回目标下的延迟与资源消耗。参见[过滤向量 Top-K](https://docs.matrixorigin.cn/mo/zh/v26.4.2.9/MatrixOne/Tutorial/cookbook/filtered-vector-search.html)。
