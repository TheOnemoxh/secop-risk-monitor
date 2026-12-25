"""End to end over the committed real-data fixtures: load, dbt build, score,
risk marts and export, driven through the CLI exactly as the nightly job does."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import psycopg
import pyarrow.parquet as pq
import pytest
from typer.testing import CliRunner

from secop.cli import app
from secop.privacy import COMPANY_NAME, is_person
from tests.conftest import FIXTURES, TEST_DB

pytestmark = [pytest.mark.postgres, pytest.mark.dbt]

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = "raw, meta, ml, staging, intermediate, marts, reference"


@pytest.fixture(scope="module")
def exported(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    base = tmp_path_factory.mktemp("e2e")
    env = {
        "SECOP_DATABASE_URL": TEST_DB,
        "SECOP_DATA_DIR": str(base / "data"),
        "SECOP_EXPORT_DIR": str(base / "export"),
        "SECOP_DBT_PROJECT_DIR": str(ROOT / "dbt"),
    }
    with psycopg.connect(TEST_DB, autocommit=True) as conn:
        conn.execute(f"DROP SCHEMA IF EXISTS {SCHEMAS} CASCADE")
    runner = CliRunner()
    loaded = runner.invoke(app, ["load-fixtures", "--path", str(FIXTURES)], env=env)
    assert loaded.exit_code == 0, loaded.output
    ran = runner.invoke(app, ["run", "--skip-extract"], env=env)
    assert ran.exit_code == 0, ran.output
    rescored = runner.invoke(app, ["score", "--reuse-model"], env=env)
    assert rescored.exit_code == 0, rescored.output
    evaluated = runner.invoke(app, ["evaluate", "--out", str(base / "evaluation.json")], env=env)
    assert evaluated.exit_code == 0, evaluated.output
    assert "Planted pattern" in evaluated.output
    out = base / "export"
    files = {p.name: p.read_text(encoding="utf-8") for p in out.glob("*.json")}
    return {"dir": out, "text": files, "json": {k: json.loads(v) for k, v in files.items()}}


def test_every_contract_is_scored(exported: dict[str, Any]) -> None:
    with psycopg.connect(TEST_DB) as conn:
        contratos, scored, risk = conn.execute(
            """select (select count(*) from marts.fct_contratos),
                      (select count(*) from ml.contract_scores),
                      (select count(*) from marts.mart_riesgo_contrato)"""
        ).fetchone()  # type: ignore[misc]
    assert contratos > 4000
    assert scored == contratos == risk


def test_red_flags_fire_on_real_data(exported: dict[str, Any]) -> None:
    with psycopg.connect(TEST_DB) as conn:
        flags = dict(
            conn.execute("select bandera, count(*) from marts.fct_banderas_rojas group by 1").fetchall()
        )
    assert flags.get("un_oferente", 0) > 0
    assert flags.get("prorroga_desproporcionada", 0) > 0
    assert flags.get("proveedor_sancionado", 0) > 0
    assert len(flags) == 9


def test_export_files(exported: dict[str, Any]) -> None:
    data = exported["json"]
    assert {"summary.json", "contracts.json", "entities.json", "suppliers.json", "quality.json"} <= set(data)
    summary = data["summary.json"]
    assert summary["kpis"]["contratos"] > 4000
    assert {b["codigo"] for b in summary["banderas"]} >= {"un_oferente", "plazo_corto"}
    contracts = data["contracts.json"]
    scores = [c["puntaje"] for c in contracts]
    assert scores == sorted(scores, reverse=True)
    assert all(c["nivel_riesgo"] in {"alto", "medio", "bajo"} for c in contracts)
    quality = data["quality.json"]
    assert quality["dbt"]["tests"] > 0
    assert quality["descartes"] is not None
    # source freshness ran, and the score weights come from dbt_project.yml
    assert {f["fuente"] for f in quality["frescura"]} >= {"secop_contratos", "secop_procesos"}
    assert all(f["estado"] == "pass" for f in quality["frescura"])
    assert summary["metodologia"]["umbral_alto"] == 50
    for c in contracts:
        level = "alto" if c["puntaje"] >= 50 else "medio" if c["puntaje"] >= 30 else "bajo"
        assert c["nivel_riesgo"] == level
    table = pq.read_table(exported["dir"] / "contratos.parquet")
    assert table.num_rows > 0
    assert "puntaje" in table.column_names


def _fixture_people() -> dict[str, str]:
    """Natural persons in the (pseudonymized) sample, by the pipeline's own rule."""
    people: dict[str, str] = {}
    for r in json.loads(_gunzip(FIXTURES / "contratos.json.gz")):
        doc = (r.get("documento_proveedor") or "").strip()
        name = (r.get("proveedor_adjudicado") or "").strip()
        if is_person(r.get("tipodocproveedor"), doc, name):
            people[doc] = name
    return {doc: name for doc, name in people.items() if len(doc) >= 6}


def test_natural_persons_are_never_exposed(exported: dict[str, Any]) -> None:
    people = _fixture_people()
    assert people, "fixtures should contain natural persons"
    parquet = pq.read_table(exported["dir"] / "contratos.parquet").to_pylist()
    blob = "\n".join(exported["text"].values()) + json.dumps(parquet, default=str, ensure_ascii=False)
    leaked_docs = [d for d in people if f'"{d}"' in blob]
    assert leaked_docs == []
    # Full names (two words or more, so a lone common word never matches) must not
    # appear anywhere: neither as supplier nor inside a contract description.
    # A citizen ID filed under an organisation's name (a data-entry slip, e.g. a
    # cédula next to "INSTITUTO COLOMBIANO DE BIENESTAR FAMILIAR") is masked as a
    # person, but that name is public and appears legitimately as an entity.
    names = {
        n.upper()
        for n in people.values()
        if len(n.split()) >= 2
        and len(n) >= 10
        and not COMPANY_NAME.search(n)
        and n.upper() != "PERSONA NATURAL"
    }
    upper_blob = blob.upper()
    leaked_names = sorted(n for n in names if n in upper_blob)
    assert leaked_names == []
    for c in exported["json"]["contracts.json"]:
        if c["es_persona_natural"]:
            assert c["proveedor"] == "Persona natural"
            assert c["documento_proveedor"].startswith("••••")
    assert not any(s["proveedor_id"].startswith("PN:") for s in exported["json"]["suppliers.json"])


def _gunzip(path: Path) -> str:
    import gzip

    return gzip.decompress(path.read_bytes()).decode("utf-8")
