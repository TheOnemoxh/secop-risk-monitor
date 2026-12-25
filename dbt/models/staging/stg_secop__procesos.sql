-- Materialized: parsing the JSON payload once is far cheaper than re-parsing it in every
-- downstream model and test (millions of rows in a full load).
{{ config(materialized='table', indexes=[{'columns': ['id_proceso']}, {'columns': ['id_portafolio']}]) }}

-- One row per procurement process (a portfolio can hold several processes or lots).
with source as (
    select
        record_key,
        loaded_at,
        payload
    from {{ source('secop', 'secop_procesos') }}
)

select
    record_key as id_proceso,
    {{ json_text('id_del_portafolio') }} as id_portafolio,
    {{ json_text('referencia_del_proceso') }} as referencia_proceso,
    {{ normalize_nit(json_text('nit_entidad')) }} as nit_entidad,
    {{ json_text('modalidad_de_contratacion') }} as modalidad,
    {{ unspsc(json_text('codigo_principal_de_categoria')) }} as codigo_unspsc,
    {{ to_ts(json_text('fecha_de_publicacion_del')) }} as publicado_en,
    {{ to_ts(json_text('fecha_de_recepcion_de')) }} as cierre_ofertas_en,
    {{ to_ts(json_text('fecha_de_apertura_efectiva')) }} as apertura_efectiva_en,
    {{ to_ts(json_text('fecha_adjudicacion')) }} as adjudicado_en,
    {{ to_numeric(json_text('precio_base')) }} as precio_base,
    {{ to_numeric(json_text('valor_total_adjudicacion')) }} as valor_adjudicado,
    {{ to_int(json_text('proveedores_invitados')) }} as proveedores_invitados,
    {{ to_int(json_text('proveedores_que_manifestaron')) }} as proveedores_manifestaron,
    {{ to_int(json_text('proveedores_unicos_con')) }} as oferentes,
    {{ to_int(json_text('respuestas_al_procedimiento')) }} as respuestas,
    {{ to_int(json_text('numero_de_lotes')) }} as numero_lotes,
    {{ json_text('estado_del_procedimiento') }} as estado_proceso,
    coalesce({{ to_bool(json_text('adjudicado')) }}, false) as adjudicado,
    case when {{ json_text('id_contrato') }} like 'CO1.%' then {{ json_text('id_contrato') }} end as id_contrato,
    {{ normalize_nit(json_text('nit_del_proveedor_adjudicado')) }} as nit_proveedor_adjudicado,
    {{ secop_url("payload ->> 'urlproceso'") }} as url_proceso,
    loaded_at
from source
