"""Datasets read from datos.gov.co and the columns the pipeline relies on.

Only the columns listed here are requested. That keeps pages small and leaves out
personal data the pipeline has no use for (bank accounts, supervisors' IDs,
legal representatives' addresses).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from secop.soda import soql_in

CONTRATOS_COLUMNS: tuple[str, ...] = (
    "id_contrato",
    "referencia_del_contrato",
    "proceso_de_compra",
    "nit_entidad",
    "codigo_entidad",
    "nombre_entidad",
    "departamento",
    "ciudad",
    "orden",
    "sector",
    "rama",
    "entidad_centralizada",
    "estado_contrato",
    "codigo_de_categoria_principal",
    "descripcion_del_proceso",
    "objeto_del_contrato",
    "tipo_de_contrato",
    "modalidad_de_contratacion",
    "justificacion_modalidad_de",
    "fecha_de_firma",
    "fecha_de_inicio_del_contrato",
    "fecha_de_fin_del_contrato",
    "duraci_n_del_contrato",
    "tipodocproveedor",
    "documento_proveedor",
    "codigo_proveedor",
    "proveedor_adjudicado",
    "es_grupo",
    "es_pyme",
    "valor_del_contrato",
    "valor_facturado",
    "valor_pagado",
    "dias_adicionados",
    "liquidaci_n",
    "origen_de_los_recursos",
    "urlproceso",
    "ultima_actualizacion",
)

PROCESOS_COLUMNS: tuple[str, ...] = (
    "id_del_proceso",
    "id_del_portafolio",
    "referencia_del_proceso",
    "nit_entidad",
    "codigo_entidad",
    "modalidad_de_contratacion",
    "tipo_de_contrato",
    "codigo_principal_de_categoria",
    "fecha_de_publicacion_del",
    "fecha_de_ultima_publicaci",
    "fecha_de_recepcion_de",
    "fecha_de_apertura_efectiva",
    "fecha_adjudicacion",
    "precio_base",
    "valor_total_adjudicacion",
    "duracion",
    "unidad_de_duracion",
    "proveedores_invitados",
    "proveedores_que_manifestaron",
    "proveedores_unicos_con",
    "respuestas_al_procedimiento",
    "conteo_de_respuestas_a_ofertas",
    "numero_de_lotes",
    "estado_del_procedimiento",
    "estado_resumen",
    "adjudicado",
    "id_contrato",
    "nit_del_proveedor_adjudicado",
    "codigoproveedor",
    "urlproceso",
)

# Modalities where several bidders are expected. Only these processes matter for
# the competition flags (single bidder, short bidding window), and they are a
# small slice of the 9M-row process dataset.
COMPETITIVE_MODALITIES: tuple[str, ...] = (
    "Licitación pública",
    "Licitación pública Obra Publica",
    "Licitación Pública Acuerdo Marco de Precios",
    "Selección Abreviada de Menor Cuantía",
    "Seleccion Abreviada Menor Cuantia Sin Manifestacion Interes",
    "Selección abreviada subasta inversa",
    "Concurso de méritos abierto",
    "Concurso de méritos con precalificación",
    "Mínima cuantía",
    "Contratación Directa (con ofertas)",
    "Contratación régimen especial (con ofertas)",
)


@dataclass(frozen=True)
class DatasetSpec:
    """How to read one dataset.

    The portal replaces every dataset in full each night, so the system field
    ``:updated_at`` changes for *all* rows daily and cannot drive an incremental
    load. Instead a daily run reads a moving window on business dates (recently
    signed or recently modified rows), and a periodic backfill re-reads the whole
    analysis window month by month to catch anything the window missed.
    """

    name: str
    dataset_id: str
    key: str
    columns: tuple[str, ...]
    window_date: str
    """Business date that places a row in the analysis window."""
    changed_date: str | None = None
    """Business 'last modified' date, when the dataset has one."""
    base_filter: str | None = None
    full_refresh: bool = False
    lookup_sql: str | None = None
    """For lookup datasets: SQL over the warehouse returning the keys to fetch."""
    required: tuple[str, ...] = ()
    """Columns every page must carry. If the portal renames or drops one of them
    the load fails instead of feeding NULLs to the models (schema drift)."""
    refresh_field: str | None = None
    refresh_sql: str | None = None
    """Incremental runs also re-read the rows whose ``refresh_field`` is among the
    keys this SQL returns (it gets the lookback start as ``%(since)s``). Used for
    processes, which change after publication (bids, award, contract id) without
    any date the API can filter on reliably."""

    @property
    def raw_table(self) -> str:
        return f"secop_{self.name}"

    def select(self) -> str:
        return ", ".join(self.columns)

    def window_where(self, start: date, end: date | None = None) -> str:
        """Rows whose window date falls in ``[start, end)``."""
        clauses = [f"{self.window_date} >= '{start.isoformat()}T00:00:00'"]
        if end is not None:
            clauses.append(f"{self.window_date} < '{end.isoformat()}T00:00:00'")
        if self.base_filter:
            clauses.append(self.base_filter)
        return " AND ".join(clauses)

    def incremental_where(self, window_start: date, today: date, lookback_days: int) -> str:
        """Daily slice: rows signed lately, plus rows modified lately (if tracked)."""
        since = (today - timedelta(days=lookback_days)).isoformat()
        recent = f"{self.window_date} >= '{since}T00:00:00'"
        if self.changed_date:
            recent = (
                f"({recent} OR ({self.changed_date} >= '{since}T00:00:00' "
                f"AND {self.window_date} >= '{window_start.isoformat()}T00:00:00'))"
            )
        return f"{recent} AND {self.base_filter}" if self.base_filter else recent


CONTRATOS = DatasetSpec(
    name="contratos",
    dataset_id="jbjy-vk9h",
    key="id_contrato",
    columns=CONTRATOS_COLUMNS,
    window_date="fecha_de_firma",
    changed_date="ultima_actualizacion",
    required=("id_contrato", "nit_entidad", "fecha_de_firma", "valor_del_contrato", "documento_proveedor"),
)

PROCESOS = DatasetSpec(
    name="procesos",
    dataset_id="p6dx-8zbt",
    key="id_del_proceso",
    columns=PROCESOS_COLUMNS,
    window_date="fecha_de_publicacion_del",
    required=("id_del_proceso", "id_del_portafolio", "modalidad_de_contratacion", "fecha_de_publicacion_del"),
    base_filter=f"modalidad_de_contratacion in {soql_in(COMPETITIVE_MODALITIES)}",
    # A process is published weeks before it is awarded; the daily window on the
    # publication date never sees it again. Re-read the processes behind every
    # contract signed or modified lately, so the award data (bidders, awarded
    # supplier, contract id) is current when the contract is analysed.
    refresh_field="id_del_portafolio",
    refresh_sql=(
        "SELECT DISTINCT payload->>'proceso_de_compra' FROM raw.secop_contratos "
        "WHERE payload->>'proceso_de_compra' IS NOT NULL "
        "AND (payload->>'fecha_de_firma' >= %(since)s OR payload->>'ultima_actualizacion' >= %(since)s) "
        "ORDER BY 1"
    ),
)

SANCIONES_COLUMNS: tuple[str, ...] = (
    "as_codigo_proveedor_objeto",
    "nombre_proveedor_objeto_de",
    "codigo_entidad_creadora",
    "nombre_entidad_creadora",
    "id_proceso",
    "id_contrato",
    "referencia_proceso",
    "numero_de_acto",
    "numero_de_version",
    "tipo_de_sancion",
    "tipo",
    "estado",
    "fecha_evento",
    "fecha_carga",
    "valor",
    "valor_pagado",
)

SANCIONES = DatasetSpec(
    name="sanciones",
    dataset_id="it5q-hg94",
    key="",  # no business key: rows are keyed by a hash of their content
    columns=SANCIONES_COLUMNS,
    window_date="fecha_evento",
    full_refresh=True,
    required=("id_contrato", "tipo", "fecha_evento"),
)

# The sanctions register names the supplier only by an internal platform code
# that matches nothing in the contracts dataset. It does name the sanctioned
# contract, so we fetch those contracts (often older than the analysis window)
# to learn the supplier's document number.
SANCIONADOS = DatasetSpec(
    name="sancionados",
    dataset_id=CONTRATOS.dataset_id,
    key="id_contrato",
    columns=(
        "id_contrato",
        "tipodocproveedor",
        "documento_proveedor",
        "proveedor_adjudicado",
        "fecha_de_firma",
    ),
    window_date="fecha_de_firma",
    full_refresh=True,
    required=("id_contrato", "documento_proveedor"),
    lookup_sql=(
        "SELECT DISTINCT payload->>'id_contrato' FROM raw.secop_sanciones "
        "WHERE payload->>'id_contrato' LIKE 'CO1.PCCNTR.%' ORDER BY 1"
    ),
)

# Order matters: a lookup dataset runs after the dataset its keys come from.
DATASETS: dict[str, DatasetSpec] = {d.name: d for d in (CONTRATOS, PROCESOS, SANCIONES, SANCIONADOS)}
