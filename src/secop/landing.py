"""Landing zone: raw API pages stored as Parquet before anything else touches them.

Every value is kept as text exactly as the API sent it; typing happens later in
dbt. Keeping the raw pages means any later step can be replayed without calling
the API again, and a schema change upstream never breaks the extraction.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

LANDING_SCHEMA = pa.schema(
    [
        pa.field("record_key", pa.string(), nullable=False),
        pa.field("extracted_at", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("payload", pa.string(), nullable=False),
    ]
)


@dataclass(frozen=True)
class LandedFile:
    path: Path
    rows: int


def _as_text(value: Any) -> Any:
    """SODA returns nested objects for some columns (e.g. URLs); store them as JSON text."""
    if isinstance(value, dict | list):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return value


def to_table(rows: Iterable[dict[str, Any]], key_field: str, extracted_at: datetime) -> pa.Table:
    keys: list[str] = []
    payloads: list[str] = []
    for row in rows:
        clean = {k: _as_text(v) for k, v in row.items() if not k.startswith(":")}
        payload = json.dumps(clean, ensure_ascii=False, sort_keys=True)
        if not key_field:
            # Datasets without a business key are keyed by their content.
            key: Any = hashlib.sha256(payload.encode()).hexdigest()
        else:
            key = row.get(key_field)
        if key is None or str(key).strip() == "":
            # Rows without a business key cannot be upserted; they are counted
            # by the caller and reported, not silently merged.
            continue
        keys.append(str(key).strip())
        payloads.append(payload)
    return pa.table(
        {
            "record_key": keys,
            "extracted_at": [extracted_at] * len(keys),
            "payload": payloads,
        },
        schema=LANDING_SCHEMA,
    )


def partition_dir(landing_dir: Path, dataset: str, run_id: str) -> Path:
    return landing_dir / dataset / f"run_id={run_id}"


def write_page(
    landing_dir: Path,
    dataset: str,
    run_id: str,
    page_no: int,
    rows: list[dict[str, Any]],
    *,
    key_field: str,
    extracted_at: datetime | None = None,
) -> LandedFile:
    table = to_table(rows, key_field, extracted_at or datetime.now(UTC))
    out_dir = partition_dir(landing_dir, dataset, run_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"part-{page_no:05d}.parquet"
    tmp = path.with_suffix(".parquet.tmp")
    pq.write_table(table, tmp, compression="zstd")
    tmp.replace(path)  # atomic: a crash never leaves a half-written page behind
    return LandedFile(path=path, rows=table.num_rows)


def iter_run_files(landing_dir: Path, dataset: str, run_id: str) -> Iterator[Path]:
    yield from sorted(partition_dir(landing_dir, dataset, run_id).glob("part-*.parquet"))


def read_file(path: Path) -> pa.Table:
    return pq.read_table(path, schema=LANDING_SCHEMA)
