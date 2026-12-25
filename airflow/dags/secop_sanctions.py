"""Weekly full refresh of the fines and sanctions register (a few hundred rows,
no business key, so it is reloaded whole), then a lookup of the contracts those
sanctions name, which identifies the sanctioned suppliers. The daily DAG picks
the changes up."""

from __future__ import annotations

from typing import Any

from airflow.sdk import dag, task
from secop_common import DEFAULT_ARGS, START, WAREHOUSE_POOL, business_date

from secop.config import get_settings


@dag(
    dag_id="secop_sanctions_weekly",
    schedule="0 3 * * 1",
    start_date=START,
    catchup=False,
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    tags=["secop", "weekly"],
    doc_md=__doc__,
)
def secop_sanctions_weekly() -> None:
    @task(pool=WAREHOUSE_POOL)
    def extract(dataset: str, *, run_id: str | None = None, logical_date: Any = None) -> dict[str, Any]:
        from secop.pipeline import extract_one

        return extract_one(
            get_settings(),
            dataset,
            mode="full",
            run_id=f"airflow-{run_id}",
            today=business_date(logical_date),
        )

    sanctions = extract.override(task_id="extract_sanctions")(dataset="sanciones")
    suppliers = extract.override(task_id="lookup_sanctioned_contracts")(dataset="sancionados")
    sanctions >> suppliers


secop_sanctions_weekly()
