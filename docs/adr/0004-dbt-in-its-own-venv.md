# 0004. dbt in its own virtualenv, rendered by Cosmos from a baked manifest

**Status:** accepted (2026-12-18)

## Context

dbt-core and Airflow pin conflicting versions of shared libraries. Rendering a
dbt project in Cosmos with `dbt ls` on every DAG parse is slow.

## Decision

The Airflow image installs dbt in `/opt/airflow/dbt-venv` and runs it as a
subprocess. `dbt parse` runs at build time, and Cosmos renders the graph from
that manifest. Every dbt model and its tests become Airflow tasks.

## Consequences

Two Python environments in one image, and the manifest must be rebuilt with the
image when models change (CI builds the image and checks the DAGs parse).
