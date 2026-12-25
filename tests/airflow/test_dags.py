"""DAG integrity tests: every DAG imports, has the expected shape and sane defaults.

Run inside the Airflow environment (``airflow/Dockerfile`` or the CI job):
    AIRFLOW_HOME=$(mktemp -d) pytest -m airflow tests/airflow
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("airflow")
pytest.importorskip("cosmos")

pytestmark = pytest.mark.airflow

DAGS_DIR = Path(__file__).resolve().parents[2] / "airflow" / "dags"
EXPECTED = {"secop_daily", "secop_sanctions_weekly", "secop_monthly_backfill"}


@pytest.fixture(scope="module")
def dagbag():  # type: ignore[no-untyped-def]
    from airflow.dag_processing.dagbag import DagBag

    # Airflow puts the DAGs folder on sys.path, which is how secop_common is found.
    sys.path.insert(0, str(DAGS_DIR))
    return DagBag(dag_folder=str(DAGS_DIR))


def test_all_dags_import_without_errors(dagbag) -> None:  # type: ignore[no-untyped-def]
    assert dagbag.import_errors == {}
    assert set(dagbag.dag_ids) == EXPECTED


@pytest.mark.parametrize("dag_id", sorted(EXPECTED))
def test_defaults(dagbag, dag_id: str) -> None:  # type: ignore[no-untyped-def]
    dag = dagbag.dags[dag_id]
    assert dag.catchup is False
    assert dag.max_active_runs == 1
    assert "secop" in dag.tags
    assert dag.timezone.name == "America/Bogota"
    for t in dag.tasks:
        assert t.retries >= 2, f"{t.task_id} has no retries"


def test_daily_order(dagbag) -> None:  # type: ignore[no-untyped-def]
    dag = dagbag.dags["secop_daily"]
    ids = set(dag.task_ids)
    assert {"extract_contratos", "load_contratos", "extract_procesos", "load_procesos"} <= ids
    assert {"score", "export_dashboard"} <= ids
    # processes are re-read for the contracts loaded in the same run
    assert "load_contratos" in dag.get_task("extract_procesos").upstream_task_ids
    assert dag.get_task("load_procesos").pool == "secop_raw_loads"
    # dbt models are rendered as their own tasks, with tests after each model
    core = {i for i in ids if i.startswith("dbt_core.")}
    risk = {i for i in ids if i.startswith("dbt_risk.")}
    assert any("fct_contratos" in i for i in core)
    assert any("mart_riesgo_contrato" in i for i in risk)
    assert not any("mart_riesgo_contrato" in i for i in core)

    score = dag.get_task("score")
    assert any(u.startswith("dbt_core.") for u in score.get_flat_relative_ids(upstream=True))
    assert any(d.startswith("dbt_risk.") for d in score.get_flat_relative_ids(upstream=False))
    export = dag.get_task("export_dashboard")
    upstream = export.get_flat_relative_ids(upstream=True)
    assert {"load_procesos", "score"} <= upstream
    assert any(u.startswith("dbt_risk.") for u in upstream)


def test_dag_is_acyclic(dagbag) -> None:  # type: ignore[no-untyped-def]
    for dag_id in EXPECTED:
        dagbag.dags[dag_id].check_cycle()


def test_backfill_month_parameter(dagbag) -> None:  # type: ignore[no-untyped-def]
    dag = dagbag.dags["secop_monthly_backfill"]
    assert dag.params["month"] is None
    assert {"target_month", "backfill"} <= set(dag.task_ids)


def test_sanctions_lookup_runs_after_the_register(dagbag) -> None:  # type: ignore[no-untyped-def]
    dag = dagbag.dags["secop_sanctions_weekly"]
    lookup = dag.get_task("lookup_sanctioned_contracts")
    assert lookup.upstream_task_ids == {"extract_sanctions"}
