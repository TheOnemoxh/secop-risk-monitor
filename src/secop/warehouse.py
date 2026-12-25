"""PostgreSQL warehouse: raw tables, run bookkeeping and idempotent loads."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql

from secop.landing import read_file

BOOTSTRAP_SQL = """
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS meta;
CREATE SCHEMA IF NOT EXISTS ml;

CREATE TABLE IF NOT EXISTS meta.extract_state (
    dataset            text PRIMARY KEY,
    last_success_on    date NOT NULL,
    last_key           text,
    changed_at         timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS meta.extract_runs (
    run_id         text NOT NULL,
    dataset        text NOT NULL,
    started_at     timestamptz NOT NULL,
    finished_at    timestamptz,
    mode           text NOT NULL CHECK (mode IN ('incremental', 'window', 'full')),
    status         text NOT NULL CHECK (status IN ('running', 'extracted', 'success', 'failed')),
    rows_extracted integer NOT NULL DEFAULT 0,
    rows_skipped   integer NOT NULL DEFAULT 0,
    rows_inserted  integer NOT NULL DEFAULT 0,
    rows_updated   integer NOT NULL DEFAULT 0,
    rows_deleted   integer NOT NULL DEFAULT 0,
    filter         text,
    last_key       text,
    error          text,
    error_kind     text,
    missing_columns text,
    PRIMARY KEY (run_id, dataset)
);
-- Upgrades of an existing warehouse. ALTER TABLE takes an exclusive lock even
-- when there is nothing to do, so each change runs only when it is missing.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'meta' AND table_name = 'extract_runs'
                      AND column_name = 'missing_columns') THEN
        ALTER TABLE meta.extract_runs
            ADD COLUMN IF NOT EXISTS rows_deleted integer NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS error_kind text,
            ADD COLUMN IF NOT EXISTS missing_columns text,
            DROP CONSTRAINT IF EXISTS extract_runs_status_check,
            ADD CONSTRAINT extract_runs_status_check
                CHECK (status IN ('running', 'extracted', 'success', 'failed'));
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS ml.contract_scores (
    id_contrato    text PRIMARY KEY,
    anomaly_score  double precision NOT NULL,
    top_features   jsonb NOT NULL,
    model_version  text NOT NULL,
    scored_at      timestamptz NOT NULL
);
"""

RAW_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS raw.{table} (
    record_key         text PRIMARY KEY,
    extracted_at       timestamptz NOT NULL,
    loaded_at          timestamptz NOT NULL DEFAULT now(),
    payload            jsonb NOT NULL
);
"""


# A full refresh that would delete more than this share of the table aborts:
# an empty or truncated answer from the portal must not wipe the register.
MAX_REPLACE_DROP = 0.10


class LoadError(RuntimeError):
    """A load refused to run because its input looks wrong."""


@dataclass(frozen=True)
class LoadResult:
    inserted: int
    updated: int
    unchanged: int
    deleted: int = 0


@dataclass(frozen=True)
class RunInfo:
    mode: str
    status: str
    rows_extracted: int
    last_key: str | None


def error_kind(exc: BaseException | str) -> str:  # noqa: PLR0911 - one return per category
    """A coarse, publishable category for a failure (the full text stays in the warehouse)."""
    from secop.soda import SodaError  # local import: soda is optional for warehouse users

    if isinstance(exc, str):
        return "other"
    if isinstance(exc, SodaError):
        text = str(exc)
        if "network error" in text or "retries exhausted" in text:
            return "network"
        if " answered 4" in text:
            return "api_4xx"
        if " answered 5" in text:
            return "api_5xx"
        return "api"
    if isinstance(exc, LoadError):
        return "load_check"
    if isinstance(exc, psycopg.Error):
        return "database"
    return "other"


def connect(database_url: str) -> psycopg.Connection[Any]:
    return psycopg.connect(database_url, autocommit=False)


def bootstrap(conn: psycopg.Connection[Any], raw_tables: Iterable[str]) -> None:
    with conn.cursor() as cur:
        cur.execute(BOOTSTRAP_SQL)
        for table in raw_tables:
            cur.execute(sql.SQL(RAW_TABLE_SQL).format(table=sql.Identifier(table)))
    conn.commit()


def last_success(conn: psycopg.Connection[Any], dataset: str) -> date | None:
    with conn.cursor() as cur:
        cur.execute("SELECT last_success_on FROM meta.extract_state WHERE dataset = %s", (dataset,))
        row = cur.fetchone()
    return row[0] if row else None


def mark_success(conn: psycopg.Connection[Any], dataset: str, on: date, last_key: str | None) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO meta.extract_state (dataset, last_success_on, last_key, changed_at)
            VALUES (%s, %s, %s, now())
            ON CONFLICT (dataset) DO UPDATE
               SET last_success_on = GREATEST(meta.extract_state.last_success_on, EXCLUDED.last_success_on),
                   last_key = EXCLUDED.last_key, changed_at = now()
            """,
            (dataset, on, last_key),
        )


def mark_extracted(
    conn: psycopg.Connection[Any], run_id: str, dataset: str, *, extracted: int, last_key: str | None
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE meta.extract_runs
               SET status = 'extracted', rows_extracted = %s, last_key = %s
             WHERE run_id = %s AND dataset = %s
            """,
            (extracted, last_key, run_id, dataset),
        )
    conn.commit()


def note_missing_columns(
    conn: psycopg.Connection[Any], run_id: str, dataset: str, columns: list[str]
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE meta.extract_runs SET missing_columns = %s WHERE run_id = %s AND dataset = %s",
            (", ".join(columns) or None, run_id, dataset),
        )
    conn.commit()


def run_info(conn: psycopg.Connection[Any], run_id: str, dataset: str) -> RunInfo | None:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT mode, status, rows_extracted, last_key FROM meta.extract_runs"
            " WHERE run_id = %s AND dataset = %s",
            (run_id, dataset),
        )
        row = cur.fetchone()
    return RunInfo(row[0], row[1], int(row[2]), row[3]) if row else None


def start_run(conn: psycopg.Connection[Any], run_id: str, dataset: str, mode: str, where: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO meta.extract_runs (run_id, dataset, started_at, mode, status, filter)
            VALUES (%s, %s, %s, %s, 'running', %s)
            ON CONFLICT (run_id, dataset) DO UPDATE
               SET started_at = EXCLUDED.started_at, status = 'running', error = NULL,
                   finished_at = NULL, mode = EXCLUDED.mode, filter = EXCLUDED.filter
            """,
            (run_id, dataset, datetime.now(UTC), mode, where),
        )
    conn.commit()


def finish_run(
    conn: psycopg.Connection[Any],
    run_id: str,
    dataset: str,
    *,
    status: str,
    extracted: int = 0,
    skipped: int = 0,
    result: LoadResult | None = None,
    last_key: str | None = None,
    error: BaseException | str | None = None,
) -> None:
    with conn.cursor() as cur:
        if status == "failed":
            # keep what the extraction already recorded; only close the run
            cur.execute(
                """
                UPDATE meta.extract_runs
                   SET finished_at = %s, status = 'failed', error = %s, error_kind = %s
                 WHERE run_id = %s AND dataset = %s
                """,
                (
                    datetime.now(UTC),
                    str(error)[:2000] if error is not None else None,
                    error_kind(error) if error is not None else "other",
                    run_id,
                    dataset,
                ),
            )
        else:
            cur.execute(
                """
                UPDATE meta.extract_runs
                   SET finished_at = %s, status = %s, rows_extracted = %s, rows_skipped = %s,
                       rows_inserted = %s, rows_updated = %s, rows_deleted = %s, last_key = %s,
                       error = NULL, error_kind = NULL
                 WHERE run_id = %s AND dataset = %s
                """,
                (
                    datetime.now(UTC),
                    status,
                    extracted,
                    skipped,
                    result.inserted if result else 0,
                    result.updated if result else 0,
                    result.deleted if result else 0,
                    last_key,
                    run_id,
                    dataset,
                ),
            )
    conn.commit()


def load_files(
    conn: psycopg.Connection[Any], table: str, files: Iterable[Path], *, replace: bool = False
) -> LoadResult:
    """Upsert landed Parquet files into ``raw.<table>``.

    Rows go through a temporary table with COPY, then one ``INSERT ... ON CONFLICT``
    updates a row only when its payload changed. Loading the same files twice
    therefore leaves the table exactly as it was (idempotent).

    A row only moves forward in time: a payload extracted earlier than the stored
    one never overwrites it, so replaying an old run cannot revert newer data.

    With ``replace=True`` (small reference datasets re-read in full) rows that
    disappeared upstream are deleted in the same transaction, unless that would
    remove more than ``MAX_REPLACE_DROP`` of the table (then ``LoadError``).
    """
    inserted = updated = unchanged = deleted = 0
    target = sql.Identifier("raw", table)
    with conn.cursor() as cur:
        cur.execute(
            "CREATE TEMP TABLE IF NOT EXISTS _stage (record_key text, extracted_at timestamptz, "
            "payload jsonb) ON COMMIT DROP"
        )
        for path in files:
            tbl = read_file(path)
            cols = tbl.to_pydict()
            with cur.copy("COPY _stage (record_key, extracted_at, payload) FROM STDIN") as copy:
                for i in range(tbl.num_rows):
                    copy.write_row((cols["record_key"][i], cols["extracted_at"][i], cols["payload"][i]))
        # The same key can appear twice in one run when a row changed while we
        # paged; keep the newest version.
        cur.execute(
            sql.SQL(
                """
                WITH latest AS (
                    SELECT DISTINCT ON (record_key) *
                      FROM _stage
                  ORDER BY record_key, extracted_at DESC
                ), upserted AS (
                    INSERT INTO {target} AS t
                           (record_key, extracted_at, payload)
                    SELECT record_key, extracted_at, payload
                      FROM latest
                    ON CONFLICT (record_key) DO UPDATE
                       SET extracted_at = EXCLUDED.extracted_at,
                           payload = EXCLUDED.payload,
                           loaded_at = now()
                     WHERE t.payload IS DISTINCT FROM EXCLUDED.payload
                       AND EXCLUDED.extracted_at >= t.extracted_at
                    RETURNING (xmax = 0) AS was_insert
                )
                SELECT count(*) FILTER (WHERE was_insert),
                       count(*) FILTER (WHERE NOT was_insert),
                       (SELECT count(*) FROM latest)
                  FROM upserted
                """
            ).format(target=target)
        )
        row = cur.fetchone()
        if row is None:  # pragma: no cover - an aggregate always returns a row
            raise RuntimeError("upsert returned no counts")
        inserted, updated, total = int(row[0]), int(row[1]), int(row[2])
        if replace:
            cur.execute(
                sql.SQL(
                    "SELECT count(*) FROM {target} t "
                    "WHERE NOT EXISTS (SELECT 1 FROM _stage s WHERE s.record_key = t.record_key)"
                ).format(target=target)
            )
            gone = int(cur.fetchone()[0])  # type: ignore[index]
            cur.execute(sql.SQL("SELECT count(*) FROM {target}").format(target=target))
            current = int(cur.fetchone()[0])  # type: ignore[index]
            if gone and gone > MAX_REPLACE_DROP * current:
                raise LoadError(
                    f"refusing to delete {gone} of {current} rows from {table}: "
                    "the new extract is empty or much smaller than the stored one"
                )
            cur.execute(
                sql.SQL(
                    "DELETE FROM {target} t "
                    "WHERE NOT EXISTS (SELECT 1 FROM _stage s WHERE s.record_key = t.record_key)"
                ).format(target=target)
            )
            deleted = cur.rowcount
        unchanged = total - inserted - updated
    return LoadResult(inserted=inserted, updated=updated, unchanged=unchanged, deleted=deleted)


def payload_keys(conn: psycopg.Connection[Any], table: str, sample: int = 1000) -> set[str]:
    """Columns present in a sample of the stored payloads (schema-drift check)."""
    with conn.cursor() as cur:
        cur.execute(
            sql.SQL(
                "SELECT DISTINCT jsonb_object_keys(payload) FROM (SELECT payload FROM {t} LIMIT %s) s"
            ).format(t=sql.Identifier("raw", table)),
            (sample,),
        )
        return {r[0] for r in cur.fetchall()}
