"""The whole pipeline as plain functions. Airflow tasks and the nightly GitHub
Actions job call these same functions, so there is one code path to test."""

from __future__ import annotations

import shutil
from datetime import date
from typing import Any

import structlog

from secop import dbt_runner, export, extract
from secop.config import Settings
from secop.datasets import DATASETS
from secop.logging import bound
from secop.scoring import run as scoring

log = structlog.get_logger(__name__)

BUILD_CORE = ["build", "--exclude", "tag:risk"]
BUILD_RISK = ["build", "--select", "tag:risk"]


def extract_one(
    settings: Settings,
    dataset: str,
    *,
    mode: extract.Mode,
    run_id: str,
    today: date,
    month: date | None = None,
) -> dict[str, Any]:
    """Extract and load one dataset; the unit of work of an Airflow task."""
    with bound(run_id=run_id, dataset=dataset):
        ext, loaded = extract.run(
            settings, DATASETS[dataset], mode=mode, run_id=run_id, today=today, month=month
        )
    return {
        "dataset": dataset,
        "extracted": ext.rows_extracted,
        "inserted": loaded.inserted,
        "updated": loaded.updated,
    }


def extract_landing(
    settings: Settings,
    dataset: str,
    *,
    mode: extract.Mode,
    run_id: str,
    today: date,
    month: date | None = None,
) -> dict[str, Any]:
    """First half of ``extract_one``: API to landing zone (an Airflow task)."""
    with bound(run_id=run_id, dataset=dataset):
        ext = extract.extract_step(
            settings, DATASETS[dataset], mode=mode, run_id=run_id, today=today, month=month
        )
    return {"dataset": dataset, "run_id": run_id, "extracted": ext.rows_extracted}


def load_landed(settings: Settings, dataset: str, *, run_id: str, today: date) -> dict[str, Any]:
    """Second half: landing zone to raw tables. Retrying it never calls the API."""
    with bound(run_id=run_id, dataset=dataset):
        loaded = extract.load_step(settings, DATASETS[dataset], run_id=run_id, today=today)
    return {
        "dataset": dataset,
        "inserted": loaded.inserted,
        "updated": loaded.updated,
        "deleted": loaded.deleted,
    }


def extract_all(settings: Settings, *, mode: extract.Mode, run_id: str, today: date) -> dict[str, Any]:
    return {name: extract_one(settings, name, mode=mode, run_id=run_id, today=today) for name in DATASETS}


def transform_and_score(settings: Settings) -> dict[str, Any]:
    target = settings.dbt_project_dir / "target"
    for stale in target.glob("run_results_*.json"):
        stale.unlink()
    for stale in (target / "sources.json",):
        stale.unlink(missing_ok=True)
    dbt_runner.run(settings, ["seed"])
    # Freshness of the raw tables (declared in _sources.yml). A stale source is
    # reported on the quality page and in the logs; it does not stop the build,
    # since yesterday's data is still better than an empty dashboard.
    dbt_runner.run(settings, ["source", "freshness"], check=False)
    dbt_runner.run(settings, BUILD_CORE)
    # the risk build overwrites run_results.json; keep the core results for the export
    shutil.copyfile(target / "run_results.json", target / "run_results_core.json")
    scored = scoring.run(settings)
    dbt_runner.run(settings, BUILD_RISK)
    return scored


def run_all(
    settings: Settings, *, mode: extract.Mode, run_id: str, today: date, skip_extract: bool = False
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    if not skip_extract:
        result["extract"] = extract_all(settings, mode=mode, run_id=run_id, today=today)
    result["score"] = transform_and_score(settings)
    result["export"] = export.export(settings)
    log.info("pipeline.done", run_id=run_id)
    return result
