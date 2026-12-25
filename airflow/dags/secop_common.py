"""Shared settings for the SECOP DAGs: default task arguments and the Cosmos
configuration that renders the dbt project as Airflow tasks."""

from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pendulum
import structlog
from cosmos import ExecutionConfig, LoadMode, ProfileConfig, ProjectConfig, RenderConfig
from cosmos.constants import InvocationMode, TestBehavior

from secop.config import get_settings
from secop.dbt_runner import connection_env

TZ = pendulum.timezone("America/Bogota")
START = pendulum.datetime(2026, 1, 1, tz=TZ)

# Tasks that write the raw tables share this one-slot pool, so the daily run,
# the weekly sanctions refresh and a manual backfill never load at the same
# time. Created by the airflow-init service (docker-compose.yml).
WAREHOUSE_POOL = "secop_raw_loads"

log = structlog.get_logger(__name__)


def notify_failure(context: dict[str, Any]) -> None:
    """Failure hook: one structured line a log alert can match on.

    Wire a real notifier (Slack, SMTP) here or with Airflow's notifier classes;
    the line carries everything an alert needs.
    """
    ti = context.get("task_instance")
    log.error(
        "secop.task_failed",
        dag_id=getattr(ti, "dag_id", None),
        task_id=getattr(ti, "task_id", None),
        run_id=getattr(ti, "run_id", None),
        try_number=getattr(ti, "try_number", None),
        exception=str(context.get("exception"))[:500],
    )


DEFAULT_ARGS: dict[str, Any] = {
    "owner": "data",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(minutes=30),
    # a hung request or query must not hold a run forever
    "execution_timeout": timedelta(hours=2),
    "on_failure_callback": notify_failure,
}

# dbt lives in its own virtualenv so its dependencies never clash with Airflow's
# (airflow/Dockerfile creates it at this path).
DBT_EXECUTABLE = os.environ.get("SECOP_DBT_EXECUTABLE", "/opt/airflow/dbt-venv/bin/dbt")


def business_date(logical_date: Any | None) -> date:
    """The run's date on Bogotá time (a manual run at 20:00 is still 'today')."""
    from secop.config import today_bogota

    if logical_date is None:
        return today_bogota()
    return pendulum.instance(logical_date).in_timezone(TZ).date()


def dbt_project_dir() -> Path:
    return get_settings().dbt_project_dir.resolve()


def project_config() -> ProjectConfig:
    settings = get_settings()
    project = dbt_project_dir()
    manifest = project / "target" / "manifest.json"
    return ProjectConfig(
        dbt_project_path=project,
        manifest_path=manifest if manifest.exists() else None,
        install_dbt_deps=False,
        env_vars=connection_env(settings.database_url)
        | {"SECOP_WINDOW_START": settings.window_start.isoformat()},
    )


def profile_config() -> ProfileConfig:
    return ProfileConfig(
        profile_name="secop",
        target_name="dev",
        profiles_yml_filepath=dbt_project_dir() / "profiles.yml",
    )


def execution_config() -> ExecutionConfig:
    return ExecutionConfig(dbt_executable_path=DBT_EXECUTABLE, invocation_mode=InvocationMode.SUBPROCESS)


def render_config(*, select: list[str] | None = None, exclude: list[str] | None = None) -> RenderConfig:
    """Parse the dbt graph from the manifest baked into the image (no ``dbt ls``
    at parse time); fall back to ``dbt ls`` when there is no manifest."""
    manifest = dbt_project_dir() / "target" / "manifest.json"
    return RenderConfig(
        load_method=LoadMode.DBT_MANIFEST if manifest.exists() else LoadMode.DBT_LS,
        select=select or [],
        exclude=exclude or [],
        test_behavior=TestBehavior.AFTER_EACH,
        # relationships tests touch two models: run them once both exist
        should_detach_multiple_parents_tests=True,
        invocation_mode=InvocationMode.SUBPROCESS,
        dbt_executable_path=DBT_EXECUTABLE,
    )
