# syntax=docker/dockerfile:1.7
# Airflow 3 with the secop package, Cosmos, and dbt in its own virtualenv.
ARG AIRFLOW_VERSION=3.4.1
ARG PYTHON_VERSION=3.12
# Pinned by digest so a rebuilt tag upstream never changes the image silently;
# Dependabot (docker ecosystem) proposes the new digest. Update the digest
# together with AIRFLOW_VERSION.
FROM apache/airflow:${AIRFLOW_VERSION}-python${PYTHON_VERSION}@sha256:b988b8debfe3aa993395fb5d276547e50c0e4dd38f53ecac457cb38586b8e3e7

ARG AIRFLOW_VERSION
ARG PYTHON_VERSION
ARG CONSTRAINTS=https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt

USER root
RUN mkdir -p /opt/secop/data /opt/secop/export && chown -R airflow:root /opt/secop
USER airflow

# dbt is isolated: its pins (protobuf, click, ...) are not Airflow's.
RUN python -m venv /opt/airflow/dbt-venv \
 && /opt/airflow/dbt-venv/bin/pip install --no-cache-dir "dbt-core~=1.12.0" "dbt-postgres~=1.11.0"

COPY --chown=airflow:root pyproject.toml README.md LICENSE /opt/secop/
COPY --chown=airflow:root src /opt/secop/src
RUN pip install --no-cache-dir --constraint "${CONSTRAINTS}" "astronomer-cosmos~=1.16.0" /opt/secop

COPY --chown=airflow:root dbt /opt/secop/dbt
# Bake the dbt manifest into the image so Cosmos renders the DAG without
# running `dbt ls` on every parse. Parsing needs no database connection.
RUN cd /opt/secop/dbt \
 && DBT_SEND_ANONYMOUS_USAGE_STATS=false /opt/airflow/dbt-venv/bin/dbt parse --profiles-dir . --quiet \
 && rm -rf logs

COPY --chown=airflow:root airflow/dags /opt/airflow/dags

ENV SECOP_DBT_PROJECT_DIR=/opt/secop/dbt \
    SECOP_DBT_EXECUTABLE=/opt/airflow/dbt-venv/bin/dbt \
    SECOP_DATA_DIR=/opt/secop/data \
    SECOP_EXPORT_DIR=/opt/secop/export

USER airflow
