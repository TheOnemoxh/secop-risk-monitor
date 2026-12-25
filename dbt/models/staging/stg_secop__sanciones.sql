-- Fines and penalty clauses registered in SECOP II.
with source as (
    select
        record_key,
        loaded_at,
        payload
    from {{ source('secop', 'secop_sanciones') }}
)

select
    record_key as id_sancion,
    {{ json_text('as_codigo_proveedor_objeto') }} as codigo_proveedor,
    {{ json_text('nombre_proveedor_objeto_de') }} as nombre_proveedor,
    {{ json_text('codigo_entidad_creadora') }} as codigo_entidad,
    {{ json_text('nombre_entidad_creadora') }} as nombre_entidad,
    {{ json_text('id_proceso') }} as id_portafolio,
    case when {{ json_text('id_contrato') }} like 'CO1.%' then {{ json_text('id_contrato') }} end as id_contrato,
    {{ json_text('numero_de_acto') }} as numero_acto,
    {{ json_text('tipo_de_sancion') }} as tipo_sancion,
    {{ json_text('estado') }} as estado,
    {{ to_ts(json_text('fecha_evento')) }}::date as fecha_evento,
    {{ to_numeric(json_text('valor')) }} as valor,
    -- Only fines and penalty clauses the platform administrator published are
    -- treated as confirmed; drafts, pending and rejected records are not.
    coalesce(
        {{ json_text('estado') }} = 'Publicado por el administrador de la plataforma'
        and {{ json_text('tipo_de_sancion') }} in ('Multa', 'Clausula Penal'),
        false
    ) as es_confirmada,
    loaded_at
from source
