"""Download a small, *linked* slice of real SECOP data for tests and local runs.

Natural persons in it are replaced by made-up names and IDs before it is
written (``secop.privacy.pseudonymize``); companies and entities are real.

Contracts of a few departments, the processes behind them and the sanctions
register. Small enough to commit, real enough that the dbt models and risk
flags meet the actual quirks of the data (spelling variants, empty dates,
"No Definido" placeholders).
"""

from __future__ import annotations

import gzip
import json
from datetime import date
from pathlib import Path
from typing import Any

import structlog

from secop import landing, warehouse
from secop.config import Settings
from secop.datasets import CONTRATOS, DATASETS, PROCESOS, SANCIONADOS, SANCIONES
from secop.extract import dataset_pages, lookup_pages
from secop.privacy import pseudonymize
from secop.soda import SodaClient, soql_in, soql_str

log = structlog.get_logger(__name__)

CHUNK = 120


def _write(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    clean = [{k: v for k, v in r.items() if not k.startswith(":")} for r in rows]
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump(clean, fh, ensure_ascii=False, sort_keys=True, indent=0)


def fetch(client: SodaClient, departments: list[str], start: date, out_dir: Path) -> dict[str, int]:
    contratos: list[dict[str, Any]] = []
    signed_from = soql_str(f"{start.isoformat()}T00:00:00")
    where = f"departamento in {soql_in(departments)} AND fecha_de_firma >= {signed_from}"
    for rows, _ in client.iter_pages(
        CONTRATOS.dataset_id, key_field=CONTRATOS.key, select=CONTRATOS.select(), where=where
    ):
        contratos.extend(rows)

    portfolios = sorted({r["proceso_de_compra"] for r in contratos if r.get("proceso_de_compra")})
    procesos: list[dict[str, Any]] = []
    for i in range(0, len(portfolios), CHUNK):
        chunk = portfolios[i : i + CHUNK]
        for rows, _ in client.iter_pages(
            PROCESOS.dataset_id,
            key_field=PROCESOS.key,
            select=PROCESOS.select(),
            where=f"id_del_portafolio in {soql_in(chunk)}",
        ):
            procesos.extend(rows)

    # Same columns and paging as the nightly extractor: every page, not just the
    # first 50,000 rows, and only the columns the models use.
    sanciones: list[dict[str, Any]] = [
        row for rows, _ in dataset_pages(client, SANCIONES, "", 50_000, None) for row in rows
    ]
    sanctioned_ids = sorted(
        {str(r["id_contrato"]) for r in sanciones if str(r.get("id_contrato", "")).startswith("CO1.PCCNTR.")}
    )
    sancionados: list[dict[str, Any]] = []
    for rows, _ in lookup_pages(client, SANCIONADOS, sanctioned_ids):
        sancionados.extend(rows)

    # The sample is committed: natural persons are replaced by made-up ones.
    masked = pseudonymize(
        {"contratos": contratos, "procesos": procesos, "sanciones": sanciones, "sancionados": sancionados}
    )
    log.info("fixtures.pseudonymized", **masked)
    _write(out_dir / "contratos.json.gz", contratos)
    _write(out_dir / "procesos.json.gz", procesos)
    _write(out_dir / "sanciones.json.gz", sanciones)
    _write(out_dir / "sancionados.json.gz", sancionados)
    counts = {
        "contratos": len(contratos),
        "procesos": len(procesos),
        "sanciones": len(sanciones),
        "sancionados": len(sancionados),
    }
    (out_dir / "MANIFEST.json").write_text(
        json.dumps(
            {"departments": departments, "signed_from": start.isoformat(), "counts": counts},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    log.info("fixtures.done", **counts)
    return counts


def load(path: Path) -> list[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        data: list[dict[str, Any]] = json.load(fh)
    return data


def load_into_warehouse(settings: Settings, fixtures_dir: Path, run_id: str = "fixtures") -> dict[str, int]:
    """Load the committed fixtures into the ``raw`` tables, as the extractor would."""
    counts: dict[str, int] = {}
    with warehouse.connect(settings.database_url) as conn:
        warehouse.bootstrap(conn, [spec.raw_table for spec in DATASETS.values()])
        for spec in DATASETS.values():
            path = fixtures_dir / f"{spec.name}.json.gz"
            if not path.exists():
                continue
            rows = load(path)
            landing.write_page(settings.landing_dir, spec.name, run_id, 0, rows, key_field=spec.key)
            files = list(landing.iter_run_files(settings.landing_dir, spec.name, run_id))
            warehouse.load_files(conn, spec.raw_table, files, replace=spec.full_refresh)
            conn.commit()
            counts[spec.name] = len(rows)
    log.info("fixtures.loaded", **counts)
    return counts
