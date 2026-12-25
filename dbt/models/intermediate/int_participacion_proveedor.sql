{{ config(materialized='table') }}

-- Share of each supplier in the yearly contracted value of each entity.
with por_proveedor as (
    select
        nit_entidad,
        anio,
        proveedor_id,
        count(*) as contratos,
        sum(valor) as valor
    from {{ ref('int_contratos_enriquecidos') }}
    group by 1, 2, 3
),

por_entidad as (
    select
        nit_entidad,
        anio,
        sum(contratos) as contratos_entidad,
        sum(valor) as valor_entidad
    from por_proveedor
    group by 1, 2
)

select
    p.nit_entidad,
    p.anio,
    p.proveedor_id,
    p.contratos,
    p.valor,
    e.contratos_entidad,
    e.valor_entidad,
    p.valor / nullif(e.valor_entidad, 0) as participacion
from por_proveedor as p
inner join por_entidad as e using (nit_entidad, anio)
