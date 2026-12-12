# Filtered search in MatrixOne and PostgreSQL with pgvector

[Comparison guide](README.md) · [中文](../zh/pgvector.md)

> Use an isolated test environment. If a name already exists, stop and choose a fresh name. Only remove objects created for this run.

A knowledge base needs the two nearest documents within a team. The closest document overall belongs to another team. Fetching the global top two and then discarding mismatches would miss one eligible candidate.

This experiment used PostgreSQL 17.12 with pgvector 0.8.0 and standalone MatrixOne v4.2.9 (`6c05e42`). Use unused table and database names in an isolated environment with autocommit enabled. Both queries use three single-precision dimensions, Euclidean distance and document ID as a tie-breaker. Start with exact search without a vector index.

## PostgreSQL with pgvector

Use a test database with the `vector` extension enabled. The `<->` operator computes Euclidean distance. See [pgvector 0.8.0](https://github.com/pgvector/pgvector/blob/v0.8.0/README.md).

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

Store the vectors in `VECF32` and compute Euclidean distance with `L2_DISTANCE`. See [vector search](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Develop/Vector/vector_search.html).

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

## Compare candidate sets

| Query point | PostgreSQL with pgvector IDs | MatrixOne IDs |
| --- | --- | --- |
| Initial data | 2, 3 | 2, 3 |
| After moving document 4 to distance 0.5 | 4, 2 | 4, 2 |
| After deleting document 2 | 4, 3 | 4, 3 |

Both systems excluded document 1. This test checks the query predicate. Also test access controls with different user identities before deployment.

## Evaluate approximate indexes

Save the exact results for each request on representative data. Build indexes on the same snapshot and inspect the plans. Group requests by team size and filter selectivity. Measure latency, short result sets, and visibility lag after updates and deletes. For each request with eligible candidates, compute recall by dividing the number of matching exact top-K IDs by the size of the exact result set. Test requests with no eligible candidates separately.

An existing PostgreSQL application can establish a baseline with its current tables and extension. When evaluating combined retrieval, relational joins and analytics in MatrixOne, add concurrent updates and real joins. Compare latency and resource use at the same recall target. See [filtered vector top-K](https://docs.matrixorigin.cn/mo/en/v26.4.2.9/MatrixOne/Tutorial/cookbook/filtered-vector-search.html).
