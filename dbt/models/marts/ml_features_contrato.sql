-- Numeric features per contract for the Isolation Forest (src/secop/scoring).
with c as (
    select * from {{ ref('int_contratos_enriquecidos') }}
),

stats as (
    select * from {{ ref('int_estadisticas_categoria') }}
),

participacion as (
    select * from {{ ref('int_participacion_proveedor') }}
),

primera as (
    select
        proveedor_id,
        min(fecha_firma) as primera_firma
    from c
    group by 1
)

select
    c.id_contrato,
    ln(c.valor) as log_valor,
    coalesce(c.valor / nullif(s.mediana_valor, 0), 1) as razon_mediana_categoria,
    -- Bidders and bid window only exist for tenders: null (not 0) otherwise, so the
    -- model imputes a typical value instead of reading "no bidders, no time".
    case when c.es_competitiva then c.oferentes end as oferentes,
    case when c.es_competitiva then least(greatest(c.dias_para_ofertar, 0), 120) end as dias_para_ofertar,
    least(c.duracion_dias, 3650) as duracion_dias,
    c.dias_adicionados::numeric / greatest(c.duracion_dias, 1) as razon_adicion,
    coalesce(p.participacion, 0) as participacion_proveedor,
    p.contratos as contratos_proveedor_entidad_anio,
    -- Days since the supplier's first contract *in the analysis window*. Everyone
    -- looks new at the start of the window, so the feature is left out (imputed)
    -- for contracts signed in its first year, when it would mean nothing.
    case
        when c.fecha_firma >= ('{{ var("window_start") }}'::date + interval '1 year')
            then (c.fecha_firma - f.primera_firma)
    end as antiguedad_proveedor_dias,
    c.es_competitiva::int as es_competitiva,
    c.es_persona_natural::int as es_persona_natural
from c
left join stats as s on c.familia_unspsc = s.familia_unspsc and c.modalidad_grupo = s.modalidad_grupo
left join participacion as p
    on c.nit_entidad = p.nit_entidad and c.anio = p.anio and c.proveedor_id = p.proveedor_id
left join primera as f on c.proveedor_id = f.proveedor_id
