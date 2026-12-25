"""Keep the landing zone small between ephemeral runs (CI, fresh containers).

``snapshot`` writes the current raw tables to one Parquet run per dataset and
deletes older runs; ``restore`` loads that snapshot (plus any newer runs) into an
empty warehouse and recreates the extraction state, so the next run can stay
incremental even on a brand-new database.
"""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import structlog
from psycopg import sql

from secop import landing, warehouse
from secop.config import Settings
from secop.datasets import DATASETS

log = structlog.get_logger(__name__)

SNAPSHOT_RUN = "snapshot"
STATE_FILE = "_state.json"
BATCH = 100_000


def _state_path(settings: Settings) -> Path:
    return settings.landing_dir / STATE_FILE


def snapshot(settings: Settings) -> dict[str, int]:
    counts: dict[str, int] = {}
    state: dict[str, Any] = {}
    with warehouse.connect(settings.database_url) as conn:
        for spec in DATASETS.values():
            base = settings.landing_dir / spec.name
            tmp_dir = base / "run_id=_snapshot_tmp"
            shutil.rmtree(tmp_dir, ignore_errors=True)
            tmp_dir.mkdir(parents=True)
            n = part = 0
            with conn.cursor(name=f"snap_{spec.name}") as cur:
                cur.itersize = BATCH
                cur.execute(
                    sql.SQL(
                        "SELECT record_key, extracted_at, payload::text FROM {t} ORDER BY record_key"
                    ).format(t=sql.Identifier("raw", spec.raw_table))
                )
                while rows := cur.fetchmany(BATCH):
                    keys, ts, payloads = zip(*rows, strict=True)
                    table = pa.table(
                        {"record_key": list(keys), "extracted_at": list(ts), "payload": list(payloads)},
                        schema=landing.LANDING_SCHEMA,
                    )
                    pq.write_table(table, tmp_dir / f"part-{part:05d}.parquet", compression="zstd")
                    part += 1
                    n += len(rows)
            conn.commit()
            for old in base.glob("run_id=*"):
                if old != tmp_dir:
                    shutil.rmtree(old)
            tmp_dir.rename(base / f"run_id={SNAPSHOT_RUN}")
            last = warehouse.last_success(conn, spec.name)
            state[spec.name] = last.isoformat() if last else None
            counts[spec.name] = n
    _state_path(settings).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    log.info("snapshot.done", **counts)
    return counts


def restore(settings: Settings) -> dict[str, int]:
    counts: dict[str, int] = {}
    state_file = _state_path(settings)
    state: dict[str, str | None] = json.loads(state_file.read_text()) if state_file.exists() else {}
    with warehouse.connect(settings.database_url) as conn:
        warehouse.bootstrap(conn, [s.raw_table for s in DATASETS.values()])
        for spec in DATASETS.values():
            base = settings.landing_dir / spec.name
            # Snapshot first, then the newer runs in the order they were written. The
            # upsert never lets an older payload replace a newer one anyway.
            runs = sorted(
                base.glob("run_id=*"),
                key=lambda p: (p.name != f"run_id={SNAPSHOT_RUN}", p.stat().st_mtime, p.name),
            )
            total = 0
            for run_dir in runs:
                files = sorted(run_dir.glob("part-*.parquet"))
                res = warehouse.load_files(conn, spec.raw_table, files, replace=False)
                conn.commit()
                total += res.inserted + res.updated
            if state.get(spec.name):
                warehouse.mark_success(conn, spec.name, date.fromisoformat(str(state[spec.name])), None)
                conn.commit()
            counts[spec.name] = total
    log.info("restore.done", **counts)
    return counts
