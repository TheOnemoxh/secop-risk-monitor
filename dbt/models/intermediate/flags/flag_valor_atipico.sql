-- Robust z-score of ln(value) within the UNSPSC family and modality group.
with scored as (
    select
        c.id_contrato,
        c.valor,
        s.mediana_valor,
        0.6745 * (ln(c.valor) - s.mediana_log) / s.mad_log as z_robusto
    from {{ ref('int_contratos_enriquecidos') }} as c
    inner join {{ ref('int_estadisticas_categoria') }} as s
        on c.familia_unspsc = s.familia_unspsc and c.modalidad_grupo = s.modalidad_grupo
    where
        s.n >= {{ var('min_category_size') }}
        and s.mad_log > 0
        and c.valor > s.p99_valor
)

select
    id_contrato,
    'valor_atipico' as bandera,
    'Valor ' || round(valor / nullif(mediana_valor, 0))::text || ' veces la mediana de su categoría (z robusto '
    || replace(round(z_robusto::numeric, 1)::text, '.', ',') || ')' as detalle
from scored
where z_robusto > 3.5
