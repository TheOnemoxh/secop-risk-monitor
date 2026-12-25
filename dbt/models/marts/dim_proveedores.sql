{{ config(indexes=[{'columns': ['proveedor_id'], 'unique': True}]) }}

-- Suppliers. People (not companies) are masked in the public columns: their
-- contracts are public records, but a risk dashboard should not single out a
-- named individual without context.
with ultimo as (
    select distinct on (proveedor_id)
        proveedor_id,
        es_persona_natural,
        tipo_documento_proveedor,
        documento_proveedor,
        codigo_proveedor,
        nombre_proveedor,
        es_pyme
    from {{ ref('int_contratos_enriquecidos') }}
    order by proveedor_id, fecha_firma desc, id_contrato desc
),

primeros as (
    select
        proveedor_id,
        min(fecha_firma) as primera_firma
    from {{ ref('int_contratos_enriquecidos') }}
    group by 1
)

select
    u.proveedor_id,
    u.es_persona_natural,
    u.tipo_documento_proveedor,
    u.documento_proveedor,
    u.codigo_proveedor,
    u.nombre_proveedor,
    u.es_pyme,
    p.primera_firma,
    case when u.es_persona_natural then 'Persona natural' else coalesce(u.nombre_proveedor, 'Sin nombre registrado') end as nombre_publico,
    case
        when u.es_persona_natural then repeat('•', 4) || right(u.documento_proveedor, 3)
        else u.documento_proveedor
    end as documento_publico
from ultimo as u
inner join primeros as p using (proveedor_id)
