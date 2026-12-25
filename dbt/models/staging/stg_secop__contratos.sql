-- Materialized: parsing the JSON payload once is far cheaper than re-parsing it in every
-- downstream model and test (millions of rows in a full load).
{{ config(materialized='table', indexes=[{'columns': ['id_contrato']}, {'columns': ['id_portafolio']}]) }}

-- One row per electronic contract, typed and cleaned. No business filtering here.
with source as (
    select
        record_key,
        loaded_at,
        payload
    from {{ source('secop', 'secop_contratos') }}
)

select
    record_key as id_contrato,
    {{ json_text('referencia_del_contrato') }} as referencia_contrato,
    {{ json_text('proceso_de_compra') }} as id_portafolio,

    -- Buying entity
    {{ normalize_nit(json_text('nit_entidad')) }} as nit_entidad,
    {{ json_text('codigo_entidad') }} as codigo_entidad,
    upper({{ json_text('nombre_entidad') }}) as nombre_entidad,
    {{ json_text('departamento') }} as departamento,
    {{ json_text('ciudad') }} as ciudad,
    {{ json_text('orden') }} as orden,
    {{ capitalize_first(json_text('sector')) }} as sector,
    {{ json_text('rama') }} as rama,

    -- What was bought and how
    {{ capitalize_first(json_text('estado_contrato')) }} as estado_contrato,
    {{ unspsc(json_text('codigo_de_categoria_principal')) }} as codigo_unspsc,
    {{ json_text('tipo_de_contrato') }} as tipo_contrato,
    {{ json_text('modalidad_de_contratacion') }} as modalidad,
    {{ json_text('justificacion_modalidad_de') }} as justificacion_modalidad,
    coalesce({{ json_text('objeto_del_contrato') }}, {{ json_text('descripcion_del_proceso') }}) as objeto,

    -- Dates
    {{ to_ts(json_text('fecha_de_firma')) }} as firmado_en,
    {{ to_ts(json_text('fecha_de_firma')) }}::date as fecha_firma,
    {{ to_ts(json_text('fecha_de_inicio_del_contrato')) }}::date as fecha_inicio,
    {{ to_ts(json_text('fecha_de_fin_del_contrato')) }}::date as fecha_fin,
    {{ json_text('duraci_n_del_contrato') }} as duracion_texto,
    {{ to_ts(json_text('ultima_actualizacion')) }} as actualizado_en,

    -- Supplier
    {{ json_text('tipodocproveedor') }} as tipo_documento_proveedor,
    {{ supplier_document(json_text('tipodocproveedor'), json_text('documento_proveedor')) }} as documento_proveedor,
    {{ json_text('codigo_proveedor') }} as codigo_proveedor,
    {{ json_text('proveedor_adjudicado') }} as nombre_proveedor,
    {{ supplier_is_person(json_text('tipodocproveedor'), json_text('documento_proveedor'), json_text('proveedor_adjudicado')) }} as es_persona_natural,
    {{ to_bool(json_text('es_grupo')) }} as es_grupo,
    {{ to_bool(json_text('es_pyme')) }} as es_pyme,

    -- Money (COP)
    {{ to_numeric(json_text('valor_del_contrato')) }} as valor,
    {{ to_numeric(json_text('valor_facturado')) }} as valor_facturado,
    {{ to_numeric(json_text('valor_pagado')) }} as valor_pagado,
    coalesce({{ to_int(json_text('dias_adicionados')) }}, 0) as dias_adicionados,
    {{ to_bool(json_text('liquidaci_n')) }} as liquidado,
    {{ json_text('origen_de_los_recursos') }} as origen_recursos,

    {{ secop_url("payload ->> 'urlproceso'") }} as url_proceso,
    loaded_at
from source
