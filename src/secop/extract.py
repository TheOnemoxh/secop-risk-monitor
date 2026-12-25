"""Extraction: API -> landing zone (Parquet) -> ``raw`` tables in PostgreSQL.

The two halves are separate functions (``extract_step`` and ``load_step``) so
Airflow runs and retries them as separate tasks: a failed load never calls the
API again, it replays the pages already landed for that run. ``run`` chains
both for the CLI and the nightly job.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Literal, get_args

import psycopg
import structlog

from secop import landing, warehouse
from secop.config import Settings
from secop.datasets import DatasetSpec
from secop.soda import SodaClient, soql_in

log = structlog.get_logger(__name__)

Mode = Literal["incremental", "window", "full"]
MODES: tuple[str, ...] = get_args(Mode)

MIN_LOOKBACK_DAYS = 7
LOOKBACK_MARGIN_DAYS = 3


@dataclass(frozen=True)
class ExtractPlan:
    mode: Mode
    where: str


@dataclass(frozen=True)
class ExtractSummary:
    dataset: str
    run_id: str
    rows_extracted: int
    rows_landed: int
    pages: int
    last_key: str | None


@dataclass(frozen=True)
class LoadSummary:
    dataset: str
    run_id: str
    inserted: int
    updated: int
    unchanged: int
    deleted: int = 0


def plan(
    spec: DatasetSpec,
    mode: Mode,
    *,
    window_start: date,
    today: date,
    last_success: date | None = None,
    month: date | None = None,
) -> ExtractPlan:
    """Choose the SoQL filter for a run.

    * ``incremental``: rows signed (or modified) since the last successful run,
      with a safety margin; at least a week back.
    * ``window``: one calendar month of the analysis window (backfills).
    * ``full``: the whole analysis window.
    """
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}; use one of {', '.join(MODES)}")
    if spec.full_refresh:
        return ExtractPlan("full", "")
    if mode == "incremental":
        if last_success is None:
            return ExtractPlan("full", spec.window_where(window_start))
        days = max(MIN_LOOKBACK_DAYS, (today - last_success).days + LOOKBACK_MARGIN_DAYS)
        return ExtractPlan(mode, spec.incremental_where(window_start, today, days))
    if mode == "window":
        if month is None:
            raise ValueError("window mode needs the month to extract")
        first = month.replace(day=1)
        nxt = (first + timedelta(days=32)).replace(day=1)
        return ExtractPlan(mode, spec.window_where(max(first, window_start), nxt))
    return ExtractPlan("full", spec.window_where(window_start))


def refresh_since(today: date, last_success: date | None) -> str:
    """Lookback start for the refresh keys, as text comparable with SoQL timestamps."""
    days = MIN_LOOKBACK_DAYS
    if last_success is not None:
        days = max(days, (today - last_success).days + LOOKBACK_MARGIN_DAYS)
    return (today - timedelta(days=days)).isoformat()


def extract_to_landing(
    settings: Settings,
    spec: DatasetSpec,
    run_id: str,
    where: str,
    *,
    client: SodaClient,
    max_rows: int | None = None,
    keys: list[str] | None = None,
    refresh_keys: list[str] | None = None,
) -> ExtractSummary:
    extracted = landed = pages = 0
    last_key: str | None = None
    # A retry with the same run id starts from an empty partition, so pages left
    # by an earlier attempt are never loaded together with the new ones.
    shutil.rmtree(landing.partition_dir(settings.landing_dir, spec.name, run_id), ignore_errors=True)
    source = (
        lookup_pages(client, spec, keys)
        if keys is not None
        else dataset_pages(client, spec, where, settings.page_size, max_rows)
    )
    sources = [source]
    if refresh_keys and spec.refresh_field:
        sources.append(
            lookup_pages(client, spec, refresh_keys, field=spec.refresh_field, extra_where=spec.base_filter)
        )
    for rows, key in (page for src in sources for page in src):
        written = landing.write_page(settings.landing_dir, spec.name, run_id, pages, rows, key_field=spec.key)
        extracted += len(rows)
        landed += written.rows
        pages += 1
        last_key = key
    log.info("extract.done", dataset=spec.name, run_id=run_id, rows=extracted, pages=pages)
    return ExtractSummary(spec.name, run_id, extracted, landed, pages, last_key)


def dataset_pages(
    client: SodaClient, spec: DatasetSpec, where: str, page_size: int, max_rows: int | None
) -> Iterator[tuple[list[dict[str, Any]], str | None]]:
    if spec.key:
        for rows, cursor in client.iter_pages(
            spec.dataset_id,
            key_field=spec.key,
            select=spec.select(),
            where=where,
            page_size=page_size,
            max_rows=max_rows,
        ):
            yield rows, cursor.last_key
        return
    # Small reference datasets without a business key: offset paging over the
    # whole dataset, which is re-read in full every time.
    offset = 0
    while True:
        rows = client.query(
            spec.dataset_id,
            {"$select": spec.select(), "$order": ":id", "$limit": str(page_size), "$offset": str(offset)},
        )
        if not rows:
            return
        yield rows, None
        offset += len(rows)
        if len(rows) < page_size:
            return


LOOKUP_BATCH = 100


def lookup_pages(
    client: SodaClient,
    spec: DatasetSpec,
    keys: list[str],
    *,
    field: str | None = None,
    extra_where: str | None = None,
) -> Iterator[tuple[list[dict[str, Any]], str | None]]:
    """Fetch rows by key, a hundred keys per request (keeps the URL short).

    ``field`` defaults to the dataset key; a field that is not unique (a process
    portfolio holds several processes) is paged by the key within each batch.
    """
    field = field or spec.key
    for i in range(0, len(keys), LOOKUP_BATCH):
        batch = keys[i : i + LOOKUP_BATCH]
        where = f"{field} in {soql_in(batch)}"
        if extra_where:
            where = f"{where} AND {extra_where}"
        if field == spec.key:
            rows = client.query(
                spec.dataset_id, {"$select": spec.select(), "$where": where, "$limit": str(len(batch) * 5)}
            )
            if rows:
                yield rows, batch[-1]
            continue
        for rows, _ in client.iter_pages(
            spec.dataset_id, key_field=spec.key, select=spec.select(), where=where, page_size=5_000
        ):
            yield rows, None


def load_landing(
    conn: psycopg.Connection[Any], settings: Settings, spec: DatasetSpec, run_id: str
) -> LoadSummary:
    files = list(landing.iter_run_files(settings.landing_dir, spec.name, run_id))
    result = warehouse.load_files(conn, spec.raw_table, files, replace=spec.full_refresh)
    conn.commit()
    log.info("load.done", dataset=spec.name, run_id=run_id, files=len(files), **result.__dict__)
    return LoadSummary(spec.name, run_id, result.inserted, result.updated, result.unchanged, result.deleted)


def _client(settings: Settings) -> SodaClient:
    return SodaClient(
        settings.socrata_base_url,
        app_token=settings.socrata_app_token.get_secret_value() if settings.socrata_app_token else None,
        timeout_s=settings.request_timeout_s,
        max_retries=settings.max_retries,
    )


def extract_step(
    settings: Settings,
    spec: DatasetSpec,
    *,
    mode: Mode,
    run_id: str,
    today: date,
    month: date | None = None,
    client: SodaClient | None = None,
    max_rows: int | None = None,
) -> ExtractSummary:
    """Plan the run and land the pages. Records the run as ``extracted``."""
    own_client = client is None
    soda = client or _client(settings)
    with warehouse.connect(settings.database_url) as conn:
        warehouse.bootstrap(conn, [spec.raw_table])
        last = warehouse.last_success(conn, spec.name)
        chosen = plan(
            spec, mode, window_start=settings.window_start, today=today, last_success=last, month=month
        )
        warehouse.start_run(conn, run_id, spec.name, chosen.mode, chosen.where)
        try:
            keys = [str(r[0]) for r in conn.execute(spec.lookup_sql).fetchall()] if spec.lookup_sql else None
            refresh_keys = None
            if spec.refresh_sql and chosen.mode == "incremental":
                since = refresh_since(today, last)
                refresh_keys = [
                    str(r[0]) for r in conn.execute(spec.refresh_sql, {"since": since}).fetchall()
                ]
            ext = extract_to_landing(
                settings,
                spec,
                run_id,
                chosen.where,
                client=soda,
                max_rows=max_rows,
                keys=keys,
                refresh_keys=refresh_keys,
            )
            warehouse.mark_extracted(
                conn, run_id, spec.name, extracted=ext.rows_extracted, last_key=ext.last_key
            )
        except Exception as exc:
            conn.rollback()
            warehouse.finish_run(conn, run_id, spec.name, status="failed", error=exc)
            raise
        finally:
            if own_client:
                soda.close()
    return ext


def schema_drift(spec: DatasetSpec, files: list[Any]) -> tuple[list[str], list[str]]:
    """Requested columns that never appear in the first landed page.

    Socrata leaves null fields out of each row, so an optional column can be
    legitimately absent from a small page; only ``spec.required`` is fatal.
    """
    if not files:
        return [], []
    import json

    seen: set[str] = set()
    for payload in landing.read_file(files[0]).column("payload").to_pylist():
        seen.update(json.loads(payload))
    missing = [c for c in spec.columns if c not in seen]
    return [c for c in missing if c in spec.required], [c for c in missing if c not in spec.required]


def load_step(settings: Settings, spec: DatasetSpec, *, run_id: str, today: date) -> LoadSummary:
    """Load the pages landed by ``extract_step`` for this run and close the run."""
    with warehouse.connect(settings.database_url) as conn:
        warehouse.bootstrap(conn, [spec.raw_table])
        info = warehouse.run_info(conn, run_id, spec.name)
        if info is None:
            raise ValueError(f"no extraction recorded for {spec.name} in run {run_id}")
        try:
            files = sorted(landing.iter_run_files(settings.landing_dir, spec.name, run_id))
            fatal, optional = schema_drift(spec, files)
            warehouse.note_missing_columns(conn, run_id, spec.name, fatal + optional)
            if fatal:
                raise warehouse.LoadError(
                    f"{spec.name}: required columns missing from the extract: {', '.join(fatal)}"
                )
            if optional:
                log.warning("load.schema_drift", dataset=spec.name, missing=optional)
            loaded = load_landing(conn, settings, spec, run_id)
            landed = sum(
                landing.read_file(f).num_rows
                for f in landing.iter_run_files(settings.landing_dir, spec.name, run_id)
            )
            if info.mode != "window":
                warehouse.mark_success(conn, spec.name, today, info.last_key)
            warehouse.finish_run(
                conn,
                run_id,
                spec.name,
                status="success",
                extracted=info.rows_extracted,
                skipped=max(info.rows_extracted - landed, 0),
                result=warehouse.LoadResult(
                    loaded.inserted, loaded.updated, loaded.unchanged, loaded.deleted
                ),
                last_key=info.last_key,
            )
        except Exception as exc:
            conn.rollback()
            warehouse.finish_run(conn, run_id, spec.name, status="failed", error=exc)
            raise
    return loaded


def run(
    settings: Settings,
    spec: DatasetSpec,
    *,
    mode: Mode,
    run_id: str,
    today: date,
    month: date | None = None,
    client: SodaClient | None = None,
    max_rows: int | None = None,
) -> tuple[ExtractSummary, LoadSummary]:
    """Extract and load one dataset, recording the run in ``meta.extract_runs``."""
    ext = extract_step(
        settings, spec, mode=mode, run_id=run_id, today=today, month=month, client=client, max_rows=max_rows
    )
    return ext, load_step(settings, spec, run_id=run_id, today=today)
