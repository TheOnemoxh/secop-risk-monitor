"""Export the marts to the static files the dashboard reads.

Only public columns leave the warehouse: people who are suppliers appear as
"Persona natural" with a masked document, and contract descriptions are cut to
a reasonable length.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pyarrow as pa
import pyarrow.parquet as pq
import structlog
from psycopg.rows import dict_row

from secop import warehouse
from secop.config import Settings

log = structlog.get_logger(__name__)

TOP_CONTRACTS = 2000
TOP_ENTITIES = 3000
TOP_SUPPLIERS = 2000
OBJETO_MAX = 200

# A contract description often repeats the contractor's name ("prestación de
# servicios de JUAN PÉREZ ...") and sometimes the ID number. For natural persons
# both are replaced before the text leaves the warehouse.
_ESCAPE = r"regexp_replace({}, '([.*+?^${{}}()|\[\]\\])', '\\\1', 'g')"
_NAME = "trim(p.nombre_proveedor)"
_SIN_NOMBRE = f"""
    case when length({_NAME}) >= 5
         then regexp_replace(r.objeto, {_ESCAPE.format(_NAME)}, 'persona natural', 'gi')
         else r.objeto end
"""
OBJETO_PUBLICO = f"""
    case
        when not p.es_persona_natural then r.objeto
        when length(p.documento_proveedor) >= 5
            then regexp_replace(
                {_SIN_NOMBRE}, '\\m' || {_ESCAPE.format("p.documento_proveedor")} || '\\M', '••••', 'g'
            )
        else {_SIN_NOMBRE}
    end
"""

QUERIES: dict[str, str] = {
    "kpis": """
        select count(*) as contratos,
               sum(valor) as valor_total,
               count(distinct nit_entidad) as entidades,
               count(distinct proveedor_id) as proveedores,
               round(100.0 * count(*) filter (where modalidad_grupo = 'Contratación directa') / count(*), 1)
                   as pct_contratacion_directa,
               count(*) filter (where nivel_riesgo = 'alto') as contratos_riesgo_alto,
               count(*) filter (where nivel_riesgo = 'medio') as contratos_riesgo_medio,
               count(*) filter (where n_banderas > 0) as contratos_con_banderas,
               min(fecha_firma) as desde,
               max(fecha_firma) as hasta
          from marts.mart_riesgo_contrato
    """,
    "mensual": """
        select date_trunc('month', fecha_firma)::date as mes,
               count(*) as contratos,
               sum(valor) as valor,
               sum(valor) filter (where modalidad_grupo = 'Contratación directa') as valor_directa,
               count(*) filter (where nivel_riesgo = 'alto') as riesgo_alto
          from marts.mart_riesgo_contrato
         group by 1 order by 1
    """,
    "modalidades": """
        select modalidad_grupo as grupo, count(*) as contratos, sum(valor) as valor,
               count(*) filter (where nivel_riesgo = 'alto') as riesgo_alto
          from marts.mart_riesgo_contrato
         group by 1 order by valor desc
    """,
    "departamentos": """
        select coalesce(e.departamento, 'Sin dato') as departamento,
               count(*) as contratos, sum(r.valor) as valor,
               count(*) filter (where r.nivel_riesgo = 'alto') as riesgo_alto,
               round(100.0 * sum(r.n_banderas) / count(*), 1) as banderas_por_100
          from marts.mart_riesgo_contrato r
          join marts.dim_entidades e using (nit_entidad)
         group by 1 order by valor desc
    """,
    "banderas": """
        select b.codigo, b.nombre, b.severidad, b.puntos, b.descripcion, b.description_en,
               count(f.id_contrato) as contratos,
               coalesce(sum(c.valor), 0) as valor
          from reference.banderas b
          left join marts.fct_banderas_rojas f on f.bandera = b.codigo
          left join marts.fct_contratos c on c.id_contrato = f.id_contrato
         group by 1, 2, 3, 4, 5, 6
         order by b.puntos desc, contratos desc
    """,
    "distribucion": """
        select least(floor(puntaje / 10) * 10, 90)::int as desde, count(*) as contratos
          from marts.mart_riesgo_contrato group by 1 order by 1
    """,
    "contratos": f"""
        select r.id_contrato, r.fecha_firma, r.anio, r.valor, r.modalidad, r.modalidad_grupo, r.tipo_contrato,
               r.estado_contrato, left({OBJETO_PUBLICO}, {OBJETO_MAX}) as objeto, r.codigo_unspsc,
               r.oferentes, r.dias_adicionados, r.duracion_dias,
               r.nit_entidad, e.nombre_entidad, e.departamento, e.ciudad,
               p.nombre_publico as proveedor, p.documento_publico as documento_proveedor,
               p.es_persona_natural,
               r.puntaje, r.nivel_riesgo, r.n_banderas, r.banderas, r.percentil_ml, r.top_features,
               r.url_proceso
          from marts.mart_riesgo_contrato r
          join marts.dim_entidades e using (nit_entidad)
          join marts.dim_proveedores p using (proveedor_id)
         order by r.puntaje desc, r.valor desc, r.id_contrato
         limit {TOP_CONTRACTS}
    """,
    "entidades": f"""
        select * from marts.mart_resumen_entidad
         order by contratos_riesgo_alto desc, banderas_por_100 desc, valor_total desc
         limit {TOP_ENTITIES}
    """,
    "proveedores": f"""
        select proveedor_id, nombre_publico as nombre, documento_publico as documento, es_pyme, primera_firma,
               contratos, entidades, valor_total, banderas, contratos_riesgo_alto, puntaje_maximo
          from marts.mart_resumen_proveedor
         where not es_persona_natural
         order by contratos_riesgo_alto desc, banderas desc, valor_total desc
         limit {TOP_SUPPLIERS}
    """,
    "descartes": """
        select motivo_descarte as motivo, count(*) as contratos
          from intermediate.int_contratos_descartados group by 1 order by 2 desc
    """,
    "corridas": """
        select run_id, dataset, mode, status, started_at, finished_at, rows_extracted, rows_inserted,
               rows_updated, rows_skipped, rows_deleted, error_kind
          from meta.extract_runs order by started_at desc limit 60
    """,
    "cargas_diarias": """
        select loaded_at::date as dia, 'contratos' as dataset, count(*) as filas
          from raw.secop_contratos group by 1
        union all
        select loaded_at::date, 'procesos', count(*) from raw.secop_procesos group by 1
        order by 1, 2
    """,
    "modelo": """
        select model_version, count(*) as contratos, max(scored_at) as scored_at
          from ml.contract_scores group by 1
    """,
}

# Every contract with at least one indicator: the open download behind the dashboard.
# Low-risk contracts without flags stay out to keep the static site small.
PARQUET_SQL = """
    select r.id_contrato, r.fecha_firma, r.valor, r.modalidad_grupo, r.tipo_contrato, r.nit_entidad,
           e.nombre_entidad, e.departamento, p.nombre_publico as proveedor,
           p.documento_publico as documento_proveedor, r.puntaje, r.nivel_riesgo, r.n_banderas, r.url_proceso
      from marts.mart_riesgo_contrato r
      join marts.dim_entidades e using (nit_entidad)
      join marts.dim_proveedores p using (proveedor_id)
     where r.nivel_riesgo <> 'bajo' or r.n_banderas > 0
"""


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value) if value != value.to_integral_value() else int(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def _rows(conn: psycopg.Connection[Any], sql: str) -> list[dict[str, Any]]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql)
        return [{k: _jsonable(v) for k, v in row.items()} for row in cur.fetchall()]


def _dbt_summary(dbt_dir: Path) -> dict[str, Any] | None:
    """Status counts over the latest result of every dbt node. The pipeline runs
    dbt in steps, and each step overwrites run_results.json, so earlier steps
    keep a copy (``run_results_<step>.json``)."""
    target = dbt_dir / "target"
    paths = [*sorted(target.glob("run_results_*.json")), target / "run_results.json"]
    latest: dict[str, dict[str, Any]] = {}
    generated_at: str | None = None
    for path in paths:
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        stamp = data.get("metadata", {}).get("generated_at")
        if stamp and (generated_at is None or stamp > generated_at):
            generated_at = stamp
        for res in data.get("results", []):
            latest[str(res.get("unique_id"))] = res
    if not latest:
        return None
    counts: dict[str, int] = {}
    for res in latest.values():
        status = str(res.get("status"))
        counts[status] = counts.get(status, 0) + 1
    tests = sum(1 for uid in latest if uid.startswith(("test.", "unit_test.")))
    return {"generated_at": generated_at, "status": counts, "tests": tests, "nodes": len(latest)}


SCORING_VARS = ("peso_banderas", "peso_anomalia", "umbral_alto", "umbral_medio", "sancion_vigencia_anios")


def scoring_vars(dbt_dir: Path) -> dict[str, float]:
    """The score weights and thresholds as dbt computes them (dbt_project.yml
    vars), so the dashboard's methodology page never restates them by hand."""
    import yaml

    project = yaml.safe_load((dbt_dir / "dbt_project.yml").read_text(encoding="utf-8"))
    values = project.get("vars", {})
    return {k: values[k] for k in SCORING_VARS if k in values}


def _freshness(dbt_dir: Path) -> list[dict[str, Any]]:
    """Per-source result of ``dbt source freshness`` (target/sources.json)."""
    path = dbt_dir / "target" / "sources.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for res in data.get("results", []):
        uid = str(res.get("unique_id", ""))
        age = res.get("max_loaded_at_time_ago_in_s")
        out.append(
            {
                "fuente": uid.rsplit(".", 1)[-1],
                "estado": res.get("status"),
                "max_loaded_at": res.get("max_loaded_at"),
                "horas": round(age / 3600, 1) if isinstance(age, int | float) else None,
            }
        )
    return sorted(out, key=lambda r: r["fuente"])


def _write(path: Path, payload: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def export(settings: Settings) -> dict[str, int]:
    out = settings.export_dir
    out.mkdir(parents=True, exist_ok=True)
    with warehouse.connect(settings.database_url) as conn:
        data = {name: _rows(conn, sql) for name, sql in QUERIES.items()}
        with conn.cursor() as cur:
            cur.execute(PARQUET_SQL)
            names = [d.name for d in cur.description or []]
            columns = list(zip(*cur.fetchall(), strict=False)) or [() for _ in names]
    table = pa.table({n: [_jsonable(v) for v in col] for n, col in zip(names, columns, strict=True)})
    pq.write_table(table, out / "contratos.parquet", compression="zstd")

    generated_at = datetime.now(UTC).isoformat()
    _write(
        out / "summary.json",
        {
            "generated_at": generated_at,
            "window_start": settings.window_start.isoformat(),
            "metodologia": scoring_vars(settings.dbt_project_dir),
            "kpis": data["kpis"][0] if data["kpis"] else {},
            "mensual": data["mensual"],
            "modalidades": data["modalidades"],
            "departamentos": data["departamentos"],
            "banderas": data["banderas"],
            "distribucion": data["distribucion"],
        },
    )
    _write(out / "contracts.json", data["contratos"])
    _write(out / "entities.json", data["entidades"])
    _write(out / "suppliers.json", data["proveedores"])
    _write(
        out / "quality.json",
        {
            "generated_at": generated_at,
            "descartes": data["descartes"],
            "corridas": data["corridas"],
            "cargas_diarias": data["cargas_diarias"],
            "modelo": data["modelo"],
            "dbt": _dbt_summary(settings.dbt_project_dir),
            "frescura": _freshness(settings.dbt_project_dir),
        },
    )
    counts = {
        "contracts": len(data["contratos"]),
        "entities": len(data["entidades"]),
        "suppliers": len(data["proveedores"]),
        "parquet_rows": table.num_rows,
    }
    log.info("export.done", out=str(out), **counts)
    return counts


REQUIRED_FILES = ("summary.json", "contracts.json", "entities.json", "suppliers.json", "quality.json")


def check_export(out: Path, previous: dict[str, Any] | None, *, max_change: float = 0.10) -> list[str]:
    """Smoke check run before publishing. Returns the problems found (empty = ok).

    ``previous`` is the summary.json currently live. A swing of more than
    ``max_change`` in the number of contracts means something upstream broke
    (a truncated extraction, a filter gone wrong) far more often than a real
    change, so the nightly job keeps yesterday's dashboard instead.
    """
    problems = [f"{name} is missing or empty" for name in REQUIRED_FILES if not _non_empty(out / name)]
    if problems:
        return problems
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    contracts = int(summary.get("kpis", {}).get("contratos") or 0)
    if contracts == 0:
        problems.append("summary.json counts no contracts")
    if not json.loads((out / "contracts.json").read_text(encoding="utf-8")):
        problems.append("contracts.json lists no contracts")
    before = int(((previous or {}).get("kpis") or {}).get("contratos") or 0)
    if before and contracts:
        change = (contracts - before) / before
        if abs(change) > max_change:
            problems.append(
                f"contracts went from {before:,} to {contracts:,} ({change:+.1%}),"
                f" more than ±{max_change:.0%}"
            )
    return problems


def _non_empty(path: Path) -> bool:
    return path.exists() and path.stat().st_size > 2
