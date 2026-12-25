from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import httpx
import psycopg
import pytest

from secop import extract, landing, warehouse
from secop.config import Settings
from secop.datasets import CONTRATOS, PROCESOS
from secop.soda import SodaClient

TODAY = date(2026, 12, 17)
START = date(2024, 1, 1)


def test_first_incremental_run_becomes_full() -> None:
    p = extract.plan(CONTRATOS, "incremental", window_start=START, today=TODAY, last_success=None)
    assert p.mode == "full"
    assert p.where == "fecha_de_firma >= '2024-01-01T00:00:00'"


def test_incremental_lookback_covers_the_gap_since_last_success() -> None:
    p = extract.plan(
        CONTRATOS, "incremental", window_start=START, today=TODAY, last_success=date(2026, 11, 30)
    )
    # 17 days since the last success + 3 days of margin
    assert "fecha_de_firma >= '2026-11-27T00:00:00'" in p.where
    assert "ultima_actualizacion >= '2026-11-27T00:00:00'" in p.where
    assert "fecha_de_firma >= '2024-01-01T00:00:00'" in p.where


def test_incremental_lookback_is_at_least_a_week() -> None:
    p = extract.plan(
        PROCESOS, "incremental", window_start=START, today=TODAY, last_success=date(2026, 12, 16)
    )
    assert "fecha_de_publicacion_del >= '2026-12-10T00:00:00'" in p.where
    assert "modalidad_de_contratacion in (" in p.where


def test_window_mode_is_one_calendar_month() -> None:
    p = extract.plan(CONTRATOS, "window", window_start=START, today=TODAY, month=date(2025, 2, 14))
    assert p.where == "fecha_de_firma >= '2025-02-01T00:00:00' AND fecha_de_firma < '2025-03-01T00:00:00'"


def test_window_mode_needs_a_month() -> None:
    with pytest.raises(ValueError, match="month"):
        extract.plan(CONTRATOS, "window", window_start=START, today=TODAY)


def test_landing_keeps_raw_text_and_skips_rows_without_key(tmp_path: Path) -> None:
    rows: list[dict[str, Any]] = [
        {"id_contrato": "CO1.1", "valor_del_contrato": "100", "urlproceso": {"url": "https://x"}},
        {"id_contrato": "  ", "valor_del_contrato": "5"},
        {"valor_del_contrato": "7"},
    ]
    out = landing.write_page(tmp_path, "contratos", "run1", 0, rows, key_field="id_contrato")
    assert out.rows == 1
    table = landing.read_file(out.path).to_pylist()
    assert table[0]["record_key"] == "CO1.1"
    assert '"urlproceso": "{\\"url\\": \\"https://x\\"}"' in table[0]["payload"]


def _api(rows: list[dict[str, Any]]) -> SodaClient:
    def handler(request: httpx.Request) -> httpx.Response:
        where = request.url.params.get("$where", "")
        last = where.split("id_contrato > '")[-1].rstrip("')") if "id_contrato >" in where else ""
        limit = int(request.url.params["$limit"])
        page = [r for r in rows if r["id_contrato"] > last][:limit]
        return httpx.Response(200, json=page)

    return SodaClient("https://api.test", transport=httpx.MockTransport(handler), backoff_s=0)


def _rows(n: int, value: str = "100") -> list[dict[str, Any]]:
    return [
        {
            "id_contrato": f"CO1.PCCNTR.{i:04d}",
            "valor_del_contrato": value,
            "nit_entidad": "800000001",
            "fecha_de_firma": "2026-12-10T00:00:00.000",
            "documento_proveedor": "900000001",
        }
        for i in range(n)
    ]


@pytest.mark.postgres
def test_run_is_idempotent_and_tracks_changes(settings: Settings, db: psycopg.Connection[Any]) -> None:
    ext, loaded = extract.run(
        settings, CONTRATOS, mode="incremental", run_id="r1", today=TODAY, client=_api(_rows(2500))
    )
    assert (ext.rows_extracted, ext.pages) == (2500, 3)
    assert (loaded.inserted, loaded.updated) == (2500, 0)

    # Same data again: nothing changes.
    _, again = extract.run(
        settings, CONTRATOS, mode="incremental", run_id="r2", today=TODAY, client=_api(_rows(2500))
    )
    assert (again.inserted, again.updated, again.unchanged) == (0, 0, 2500)

    # A value changes upstream: only that row is updated.
    changed = _rows(2500)
    changed[10]["valor_del_contrato"] = "999"
    _, upd = extract.run(
        settings, CONTRATOS, mode="incremental", run_id="r3", today=TODAY, client=_api(changed)
    )
    assert (upd.inserted, upd.updated) == (0, 1)

    runs = db.execute(
        "SELECT run_id, mode, status, rows_extracted FROM meta.extract_runs ORDER BY run_id"
    ).fetchall()
    assert runs == [
        ("r1", "full", "success", 2500),
        ("r2", "incremental", "success", 2500),
        ("r3", "incremental", "success", 2500),
    ]
    assert warehouse.last_success(db, "contratos") == TODAY
    assert db.execute(
        "SELECT payload->>'valor_del_contrato' FROM raw.secop_contratos WHERE record_key = 'CO1.PCCNTR.0010'"
    ).fetchone() == ("999",)


@pytest.mark.postgres
def test_failed_run_is_recorded_and_does_not_move_state(
    settings: Settings, db: psycopg.Connection[Any]
) -> None:
    broken = SodaClient(
        "https://api.test",
        transport=httpx.MockTransport(lambda r: httpx.Response(400, text="nope")),
        backoff_s=0,
    )
    with pytest.raises(Exception, match="400"):
        extract.run(settings, CONTRATOS, mode="incremental", run_id="bad", today=TODAY, client=broken)
    status, error = db.execute("SELECT status, error FROM meta.extract_runs WHERE run_id = 'bad'").fetchone()  # type: ignore[misc]
    assert status == "failed"
    assert "400" in error
    assert warehouse.last_success(db, "contratos") is None


@pytest.mark.postgres
def test_window_backfill_does_not_advance_incremental_state(
    settings: Settings, db: psycopg.Connection[Any]
) -> None:
    extract.run(
        settings,
        CONTRATOS,
        mode="window",
        run_id="w1",
        today=TODAY,
        month=date(2025, 1, 1),
        client=_api(_rows(3)),
    )
    assert warehouse.last_success(db, "contratos") is None


@pytest.mark.postgres
def test_duplicate_keys_in_one_run_keep_the_latest(settings: Settings, db: psycopg.Connection[Any]) -> None:
    warehouse.bootstrap(db, ["secop_contratos"])
    landing.write_page(
        settings.landing_dir, "contratos", "d1", 0, [{"id_contrato": "K", "v": "1"}], key_field="id_contrato"
    )
    landing.write_page(
        settings.landing_dir, "contratos", "d1", 1, [{"id_contrato": "K", "v": "2"}], key_field="id_contrato"
    )
    res = extract.load_landing(db, settings, CONTRATOS, "d1")
    assert res.inserted == 1
    assert db.execute("SELECT payload->>'v' FROM raw.secop_contratos").fetchone() == ("2",)


@pytest.mark.postgres
def test_full_refresh_dataset_drops_rows_that_disappeared(
    settings: Settings, db: psycopg.Connection[Any]
) -> None:
    from secop.datasets import SANCIONES

    def api(rows: list[dict[str, Any]]) -> SodaClient:
        def handler(request: httpx.Request) -> httpx.Response:
            offset = int(request.url.params.get("$offset", "0"))
            limit = int(request.url.params["$limit"])
            return httpx.Response(200, json=rows[offset : offset + limit])

        return SodaClient("https://api.test", transport=httpx.MockTransport(handler), backoff_s=0)

    first = [
        {
            "numero_de_acto": str(i),
            "estado": "Publicado",
            "id_contrato": f"C{i}",
            "tipo": "Multa",
            "fecha_evento": "x",
        }
        for i in range(1500)
    ]
    extract.run(settings, SANCIONES, mode="incremental", run_id="s1", today=TODAY, client=api(first))
    assert db.execute("SELECT count(*) FROM raw.secop_sanciones").fetchone() == (1500,)

    _, loaded = extract.run(
        settings, SANCIONES, mode="incremental", run_id="s2", today=TODAY, client=api(first[:1450])
    )
    assert loaded.deleted == 50
    assert db.execute("SELECT count(*) FROM raw.secop_sanciones").fetchone() == (1450,)
    assert db.execute("SELECT rows_deleted FROM meta.extract_runs WHERE run_id = 's2'").fetchone() == (50,)


@pytest.mark.postgres
def test_full_refresh_with_empty_or_truncated_api_keeps_rows(
    settings: Settings, db: psycopg.Connection[Any]
) -> None:
    from secop.datasets import SANCIONES

    rows = [
        {"numero_de_acto": str(i), "id_contrato": f"C{i}", "tipo": "Multa", "fecha_evento": "x"}
        for i in range(200)
    ]

    def api(served: list[dict[str, Any]]) -> SodaClient:
        def handler(request: httpx.Request) -> httpx.Response:
            offset = int(request.url.params.get("$offset", "0"))
            return httpx.Response(200, json=served[offset : offset + int(request.url.params["$limit"])])

        return SodaClient("https://api.test", transport=httpx.MockTransport(handler), backoff_s=0)

    extract.run(settings, SANCIONES, mode="full", run_id="s1", today=TODAY, client=api(rows))
    for run_id, served in (("empty", []), ("half", rows[:100])):
        with pytest.raises(warehouse.LoadError, match="refusing to delete"):
            extract.run(settings, SANCIONES, mode="full", run_id=run_id, today=TODAY, client=api(served))
        assert db.execute("SELECT count(*) FROM raw.secop_sanciones").fetchone() == (200,)
    kind = db.execute("SELECT status, error_kind FROM meta.extract_runs WHERE run_id = 'half'").fetchone()
    assert kind == ("failed", "load_check")


@pytest.mark.postgres
def test_an_older_run_never_overwrites_newer_data(settings: Settings, db: psycopg.Connection[Any]) -> None:
    from datetime import UTC, datetime

    warehouse.bootstrap(db, ["secop_contratos"])
    old = datetime(2026, 12, 1, tzinfo=UTC)
    new = datetime(2026, 12, 2, tzinfo=UTC)
    landing.write_page(
        settings.landing_dir,
        "contratos",
        "new",
        0,
        [{"id_contrato": "K", "v": "new"}],
        key_field="id_contrato",
        extracted_at=new,
    )
    landing.write_page(
        settings.landing_dir,
        "contratos",
        "old",
        0,
        [{"id_contrato": "K", "v": "old"}],
        key_field="id_contrato",
        extracted_at=old,
    )
    extract.load_landing(db, settings, CONTRATOS, "new")
    replay = extract.load_landing(db, settings, CONTRATOS, "old")
    assert (replay.inserted, replay.updated) == (0, 0)
    assert db.execute("SELECT payload->>'v' FROM raw.secop_contratos").fetchone() == ("new",)


@pytest.mark.postgres
def test_retry_with_the_same_run_id_drops_pages_of_the_failed_attempt(
    settings: Settings, db: psycopg.Connection[Any]
) -> None:
    # A first attempt landed 3 pages (2500 rows), then the task was retried and
    # the API now returns 1000 rows: only those may be loaded.
    extract.extract_step(settings, CONTRATOS, mode="full", run_id="r", today=TODAY, client=_api(_rows(2500)))
    extract.extract_step(settings, CONTRATOS, mode="full", run_id="r", today=TODAY, client=_api(_rows(1000)))
    loaded = extract.load_step(settings, CONTRATOS, run_id="r", today=TODAY)
    assert loaded.inserted == 1000
    assert len(list(landing.iter_run_files(settings.landing_dir, "contratos", "r"))) == 1


@pytest.mark.postgres
def test_a_failed_load_is_retried_without_calling_the_api(
    settings: Settings, db: psycopg.Connection[Any]
) -> None:
    ext = extract.extract_step(
        settings, CONTRATOS, mode="incremental", run_id="a1", today=TODAY, client=_api(_rows(10))
    )
    assert db.execute("SELECT status FROM meta.extract_runs WHERE run_id = 'a1'").fetchone() == ("extracted",)
    # the load (the retried task) needs no client at all
    loaded = extract.load_step(settings, CONTRATOS, run_id="a1", today=TODAY)
    assert (ext.rows_extracted, loaded.inserted) == (10, 10)
    assert db.execute(
        "SELECT status, rows_extracted FROM meta.extract_runs WHERE run_id = 'a1'"
    ).fetchone() == (
        "success",
        10,
    )


@pytest.mark.postgres
def test_load_fails_when_a_required_column_disappears(
    settings: Settings, db: psycopg.Connection[Any]
) -> None:
    rows = _rows(5)
    for r in rows:
        r["valor_del_contrat"] = r.pop("valor_del_contrato")  # renamed upstream
    with pytest.raises(warehouse.LoadError, match="valor_del_contrato"):
        extract.run(settings, CONTRATOS, mode="full", run_id="drift", today=TODAY, client=_api(rows))
    assert db.execute("SELECT count(*) FROM raw.secop_contratos").fetchone() == (0,)
    missing = db.execute("SELECT missing_columns FROM meta.extract_runs WHERE run_id = 'drift'").fetchone()
    assert missing is not None
    assert "valor_del_contrato" in missing[0]


@pytest.mark.postgres
def test_incremental_processes_reread_the_portfolios_of_recent_contracts(
    settings: Settings, db: psycopg.Connection[Any]
) -> None:
    """A process published weeks ago and awarded now must be read again (BUG-01)."""
    warehouse.bootstrap(db, ["secop_contratos", "secop_procesos"])
    landing.write_page(
        settings.landing_dir,
        "contratos",
        "c",
        0,
        [
            {
                "id_contrato": "C-new",
                "proceso_de_compra": "PORT-1",
                "fecha_de_firma": "2026-12-15T00:00:00.000",
            },
            {
                "id_contrato": "C-old",
                "proceso_de_compra": "PORT-2",
                "fecha_de_firma": "2025-01-15T00:00:00.000",
            },
        ],
        key_field="id_contrato",
    )
    extract.load_landing(db, settings, CONTRATOS, "c")
    warehouse.mark_success(db, "procesos", date(2026, 12, 16), None)
    db.commit()

    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        where = request.url.params.get("$where", "")
        seen.append(where)
        if "id_del_portafolio in" in where and "id_del_proceso >" not in where:
            return httpx.Response(
                200,
                json=[
                    {
                        "id_del_proceso": "P-1",
                        "id_del_portafolio": "PORT-1",
                        "modalidad_de_contratacion": "Licitación pública",
                        "fecha_de_publicacion_del": "2026-10-01T00:00:00.000",
                        "proveedores_unicos_con": "1",
                    }
                ],
            )
        return httpx.Response(200, json=[])

    client = SodaClient("https://api.test", transport=httpx.MockTransport(handler), backoff_s=0)
    _, loaded = extract.run(settings, PROCESOS, mode="incremental", run_id="p", today=TODAY, client=client)
    refresh = [w for w in seen if "id_del_portafolio in" in w]
    assert refresh
    assert "'PORT-1'" in refresh[0]
    assert "PORT-2" not in refresh[0]
    assert "modalidad_de_contratacion in (" in refresh[0]
    assert loaded.inserted == 1
    assert db.execute(
        "SELECT payload->>'proveedores_unicos_con' FROM raw.secop_procesos WHERE record_key = 'P-1'"
    ).fetchone() == ("1",)


def test_unknown_mode_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown mode"):
        extract.plan(CONTRATOS, "incremently", window_start=START, today=TODAY)  # type: ignore[arg-type]


def test_lookup_fetches_keys_in_batches() -> None:
    from secop.datasets import SANCIONADOS
    from secop.extract import LOOKUP_BATCH, lookup_pages

    calls: list[dict[str, str]] = []

    class FakeClient:
        def query(self, dataset_id: str, params: dict[str, str]) -> list[dict[str, str]]:
            calls.append(params)
            return [{"id_contrato": "x"}] if len(calls) == 1 else []

    keys = [f"CO1.PCCNTR.{i}" for i in range(LOOKUP_BATCH + 5)]
    pages = list(lookup_pages(FakeClient(), SANCIONADOS, keys))  # type: ignore[arg-type]
    assert len(calls) == 2
    assert "id_contrato in ('CO1.PCCNTR.0', " in calls[0]["$where"]
    assert calls[1]["$where"].count("CO1.PCCNTR.") == 5
    assert pages == [([{"id_contrato": "x"}], keys[LOOKUP_BATCH - 1])]
