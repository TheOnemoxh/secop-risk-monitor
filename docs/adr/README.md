# Architecture decision records

Short records of the decisions that shaped the pipeline: the context, what was
decided, and what it costs.

| # | Decision |
|---|---|
| [0001](0001-incremental-by-business-date.md) | Incremental loads by business date and keyset paging |
| [0002](0002-hybrid-risk-score.md) | A hybrid score where rules dominate the model |
| [0003](0003-static-dashboard-nightly-actions.md) | A static dashboard refreshed by a nightly GitHub Actions job |
| [0004](0004-dbt-in-its-own-venv.md) | dbt in its own virtualenv, rendered by Cosmos from a baked manifest |
| [0005](0005-masking-natural-persons.md) | Natural persons are masked at export, decided by document type and name |
