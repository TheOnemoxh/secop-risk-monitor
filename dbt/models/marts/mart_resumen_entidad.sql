{{ config(tags=['risk']) }}

-- Entity scorecard over the whole analysis window.
with r as (
    select * from {{ ref('mart_riesgo_contrato') }}
),

por_proveedor as (
    select
        nit_entidad,
        proveedor_id,
        sum(valor) as valor
    from r
    group by 1, 2
),

hhi as (
    -- Herfindahl-Hirschman index of supplier concentration (0-10,000).
    select
        nit_entidad,
        round(sum(power(100 * valor / nullif(total, 0), 2)))::int as hhi
    from (select
        *,
        sum(valor) over (partition by nit_entidad) as total
    from por_proveedor) as s
    group by 1
)

select
    e.nit_entidad,
    e.nombre_entidad,
    e.departamento,
    e.ciudad,
    e.orden,
    e.sector,
    count(*) as contratos,
    sum(r.valor) as valor_total,
    count(distinct r.proveedor_id) as proveedores,
    round(100.0 * count(*) filter (where r.modalidad_grupo = 'Contratación directa') / count(*), 1)
        as pct_contratacion_directa,
    round(
        100.0 * sum(r.valor) filter (where r.modalidad_grupo = 'Contratación directa')
        / nullif(sum(r.valor), 0), 1
    ) as pct_valor_directa,
    h.hhi,
    sum(r.n_banderas) as banderas,
    round(100.0 * sum(r.n_banderas) / count(*), 1) as banderas_por_100,
    count(*) filter (where r.nivel_riesgo = 'alto') as contratos_riesgo_alto,
    round(avg(r.puntaje), 1) as puntaje_promedio
from r
inner join {{ ref('dim_entidades') }} as e using (nit_entidad)
left join hhi as h using (nit_entidad)
group by e.nit_entidad, e.nombre_entidad, e.departamento, e.ciudad, e.orden, e.sector, h.hhi
