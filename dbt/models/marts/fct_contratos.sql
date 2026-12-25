{{ config(
    materialized='table',
    indexes=[
        {'columns': ['id_contrato'], 'unique': True},
        {'columns': ['nit_entidad']},
        {'columns': ['proveedor_id']},
        {'columns': ['fecha_firma']},
    ],
) }}

-- One row per analysable contract. A plain table rebuilt on every run: its
-- columns come from contracts, processes and seeds, so an incremental merge on
-- the contract's own loaded_at would keep stale process data and never drop a
-- contract that was later discarded. The projection is cheap next to the
-- models it reads from.
select
    id_contrato,
    referencia_contrato,
    id_portafolio,
    id_proceso,
    nit_entidad,
    proveedor_id,
    fecha_firma,
    anio,
    fecha_inicio,
    fecha_fin,
    duracion_dias,
    dias_adicionados,
    estado_contrato,
    tipo_contrato,
    modalidad,
    modalidad_grupo,
    es_competitiva,
    exige_pluralidad,
    justificacion_modalidad,
    codigo_unspsc,
    segmento_unspsc,
    familia_unspsc,
    objeto,
    departamento,
    valor,
    valor_pagado,
    precio_base,
    oferentes,
    dias_para_ofertar,
    url_proceso,
    loaded_at
from {{ ref('int_contratos_enriquecidos') }}
