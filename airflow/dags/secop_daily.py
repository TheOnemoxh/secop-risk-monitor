"""Daily refresh: extract what changed, build the warehouse, score anomalies,
build the risk marts and export the dashboard data.

Extraction and loading are separate tasks: a failed load is retried from the
pages already landed, without calling the API again. Processes are extracted
after the contracts are loaded, because the processes behind recently signed
contracts are re-read to pick up their award data."""

from __future__ import annotations

from typing import Any

from airflow.sdk import Param, dag, task
from cosmos import DbtTaskGroup
from secop_common import (
    DEFAULT_ARGS,
    START,
    WAREHOUSE_POOL,
    business_date,
    execution_config,
    profile_config,
    project_config,
    render_config,
)

from secop.config import get_settings


@dag(
    dag_id="secop_daily",
    schedule="30 4 * * *",
    start_date=START,
    catchup=False,
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    params={
        "skip_extract": Param(
            False,
            type="boolean",
            description="Use what is already in the warehouse (offline demo after `secop load-fixtures`)",
        )
    },
    tags=["secop", "daily"],
    doc_md=__doc__,
)
def secop_daily() -> None:
    @task
    def extract(
        dataset: str,
        *,
        run_id: str | None = None,
        logical_date: Any = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        from secop.pipeline import extract_landing

        if params and params.get("skip_extract"):
            return {"dataset": dataset, "skipped": True}
        return extract_landing(
            get_settings(),
            dataset,
            mode="incremental",
            run_id=f"airflow-{run_id}",
            today=business_date(logical_date),
        )

    @task(pool=WAREHOUSE_POOL)
    def load(extracted: dict[str, Any], *, logical_date: Any = None) -> dict[str, Any]:
        from secop.pipeline import load_landed

        if extracted.get("skipped"):
            return extracted
        return load_landed(
            get_settings(),
            extracted["dataset"],
            run_id=extracted["run_id"],
            today=business_date(logical_date),
        )

    contratos = load.override(task_id="load_contratos")(
        extract.override(task_id="extract_contratos")("contratos")
    )
    procesos_ext = extract.override(task_id="extract_procesos")("procesos")
    procesos = load.override(task_id="load_procesos")(procesos_ext)
    contratos >> procesos_ext

    core = DbtTaskGroup(
        group_id="dbt_core",
        project_config=project_config(),
        profile_config=profile_config(),
        execution_config=execution_config(),
        render_config=render_config(exclude=["tag:risk"]),
    )

    @task
    def score() -> dict[str, Any]:
        from secop.scoring.run import run

        return run(get_settings(), retrain=None)

    risk = DbtTaskGroup(
        group_id="dbt_risk",
        project_config=project_config(),
        profile_config=profile_config(),
        execution_config=execution_config(),
        render_config=render_config(select=["tag:risk"]),
    )

    @task
    def export_dashboard() -> dict[str, int]:
        from secop.export import export

        return export(get_settings())

    procesos >> core >> score() >> risk >> export_dashboard()


secop_daily()
