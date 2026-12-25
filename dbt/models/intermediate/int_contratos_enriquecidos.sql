{{ config(materialized='table', indexes=[
    {'columns': ['id_contrato'], 'unique': True},
    {'columns': ['nit_entidad', 'proveedor_id']},
]) }}

-- Valid contracts with process facts and the derived measures the risk flags use.
with contratos as (
    select * from {{ ref('int_contratos_validados') }} where motivo_descarte is null
),

procesos as (
    select * from {{ ref('int_procesos_por_contrato') }}
)

select
    c.id_contrato,
    c.referencia_contrato,
    c.id_portafolio,
    p.id_proceso,
    c.nit_entidad,
    c.nombre_entidad,
    c.departamento,
    c.ciudad,
    c.orden,
    c.sector,
    c.estado_contrato,
    c.codigo_unspsc,
    left(c.codigo_unspsc, 2) as segmento_unspsc,
    left(c.codigo_unspsc, 4) as familia_unspsc,
    c.tipo_contrato,
    c.modalidad,
    c.modalidad_grupo,
    c.es_competitiva,
    c.exige_pluralidad,
    c.justificacion_modalidad,
    c.objeto,
    c.firmado_en,
    c.fecha_firma,
    extract(year from c.fecha_firma)::int as anio,
    c.fecha_inicio,
    c.fecha_fin,
    -- Original duration as declared ("6 Mes(es)"); SECOP sometimes moves the end
    -- date when a contract is extended, so the declared text is more reliable.
    coalesce(
        {{ duration_days('c.duracion_texto') }},
        greatest((c.fecha_fin - c.fecha_inicio) - c.dias_adicionados, 0)
    ) as duracion_dias,
    c.dias_adicionados,
    case when c.es_persona_natural then 'PN:' else 'PJ:' end || c.documento_proveedor as proveedor_id,
    c.tipo_documento_proveedor,
    c.documento_proveedor,
    c.codigo_proveedor,
    c.nombre_proveedor,
    c.es_persona_natural,
    c.es_pyme,
    c.valor,
    c.valor_pagado,
    p.precio_base,
    p.oferentes,
    p.publicado_en,
    p.cierre_ofertas_en,
    {{ days_between('p.cierre_ofertas_en', 'p.publicado_en') }} as dias_para_ofertar,
    c.url_proceso,
    c.loaded_at
from contratos as c
left join procesos as p on c.id_contrato = p.id_contrato
