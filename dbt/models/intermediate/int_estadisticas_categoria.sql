{{ config(materialized='table') }}

-- Value distribution per UNSPSC family and modality group, on a log scale.
-- Median and MAD (median absolute deviation) give a robust z-score that a few
-- huge contracts cannot distort the way a mean and standard deviation would.
with base as (
    select
        familia_unspsc,
        modalidad_grupo,
        ln(valor) as log_valor,
        valor
    from {{ ref('int_contratos_enriquecidos') }}
    where familia_unspsc is not null
),

centro as (
    select
        familia_unspsc,
        modalidad_grupo,
        count(*) as n,
        percentile_cont(0.5) within group (order by log_valor) as mediana_log,
        percentile_cont(0.5) within group (order by valor) as mediana_valor,
        percentile_cont(0.99) within group (order by valor) as p99_valor
    from base
    group by 1, 2
),

dispersion as (
    select
        b.familia_unspsc,
        b.modalidad_grupo,
        percentile_cont(0.5) within group (order by abs(b.log_valor - c.mediana_log)) as mad_log
    from base as b
    inner join centro as c using (familia_unspsc, modalidad_grupo)
    group by 1, 2
)

select
    c.*,
    d.mad_log
from centro as c
inner join dispersion as d using (familia_unspsc, modalidad_grupo)
