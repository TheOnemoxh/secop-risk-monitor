"""Monthly backfill: re-read one whole month of contracts and processes to catch
late edits the daily lookback missed. Defaults to the previous month; trigger it
by hand with another ``month`` to load history."""

from __future__ import annotations

from typing import Any

from airflow.sdk import Param, dag, task
from secop_common import DEFAULT_ARGS, START, WAREHOUSE_POOL, business_date

from secop.config import get_settings


@dag(
    dag_id="secop_monthly_backfill",
    schedule="0 2 3 * *",
    start_date=START,
    catchup=False,
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    params={
        "month": Param(
            None,
            type=["null", "string"],
            pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
            description="YYYY-MM; empty means the month before the run date",
        )
    },
    tags=["secop", "monthly"],
    doc_md=__doc__,
)
def secop_monthly_backfill() -> None:
    @task
    def target_month(*, params: dict[str, Any] | None = None, logical_date: Any = None) -> str:
        from datetime import timedelta

        if params and params.get("month"):
            return str(params["month"])
        first = business_date(logical_date).replace(day=1)
        return (first - timedelta(days=1)).strftime("%Y-%m")

    @task(pool=WAREHOUSE_POOL)
    def backfill(
        dataset: str, month: str, *, run_id: str | None = None, logical_date: Any = None
    ) -> dict[str, Any]:
        from datetime import date

        from secop.pipeline import extract_one

        return extract_one(
            get_settings(),
            dataset,
            mode="window",
            run_id=f"airflow-{run_id}",
            today=business_date(logical_date),
            month=date.fromisoformat(f"{month}-01"),
        )

    backfill.partial(month=target_month()).expand(dataset=["contratos", "procesos"])


secop_monthly_backfill()
