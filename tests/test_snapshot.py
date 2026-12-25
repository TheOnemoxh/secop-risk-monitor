from __future__ import annotations

from datetime import date
from typing import Any

import psycopg
import pytest

from secop import fixtures, snapshot, warehouse
from secop.config import Settings

from .conftest import FIXTURES


@pytest.mark.postgres
def test_snapshot_then_restore_rebuilds_raw_tables_and_state(
    settings: Settings, db: psycopg.Connection[Any]
) -> None:
    fixtures.load_into_warehouse(settings, FIXTURES)
    warehouse.mark_success(db, "contratos", date(2026, 12, 1), None)
    db.commit()
    before = db.execute(
        "SELECT count(*), md5(string_agg(payload::text, '' ORDER BY record_key)) FROM raw.secop_contratos"
    ).fetchone()

    counts = snapshot.snapshot(settings)
    assert before is not None
    assert counts["contratos"] == before[0]
    runs = sorted(p.name for p in (settings.landing_dir / "contratos").iterdir())
    assert runs == ["run_id=snapshot"]

    db.execute("DROP SCHEMA raw, meta CASCADE")
    db.commit()
    snapshot.restore(settings)
    after = db.execute(
        "SELECT count(*), md5(string_agg(payload::text, '' ORDER BY record_key)) FROM raw.secop_contratos"
    ).fetchone()
    assert after == before
    assert warehouse.last_success(db, "contratos") == date(2026, 12, 1)
