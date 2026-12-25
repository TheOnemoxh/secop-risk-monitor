{{ config(tags=['risk']) }}

-- Supplier scorecard. Public columns only: people are masked in dim_proveedores.
select
    p.proveedor_id,
    p.es_persona_natural,
    p.nombre_publico,
    p.documento_publico,
    p.es_pyme,
    p.primera_firma,
    count(*) as contratos,
    count(distinct r.nit_entidad) as entidades,
    sum(r.valor) as valor_total,
    sum(r.n_banderas) as banderas,
    count(*) filter (where r.nivel_riesgo = 'alto') as contratos_riesgo_alto,
    max(r.puntaje) as puntaje_maximo
from {{ ref('mart_riesgo_contrato') }} as r
inner join {{ ref('dim_proveedores') }} as p using (proveedor_id)
group by 1, 2, 3, 4, 5, 6
