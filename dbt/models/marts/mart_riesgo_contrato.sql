{{ config(tags=['risk'], indexes=[
    {'columns': ['id_contrato'], 'unique': True},
    {'columns': ['puntaje']},
]) }}

-- Risk score per contract (0-100): red-flag points (capped at 100) and the anomaly
-- model's percentile, weighted by the vars peso_banderas / peso_anomalia
-- (0.7 and 30); levels by umbral_alto / umbral_medio (50 and 30). The export
-- publishes the same vars so the dashboard never restates them by hand.
-- Built after the scoring step.
with contratos as (
    select * from {{ ref('fct_contratos') }}
),

banderas as (
    select
        id_contrato,
        count(*) as n_banderas,
        sum(puntos) as puntos_banderas,
        jsonb_agg(
            jsonb_build_object('codigo', bandera, 'nombre', nombre, 'severidad', severidad, 'detalle', detalle)
            order by puntos desc, bandera
        ) as banderas
    from {{ ref('fct_banderas_rojas') }}
    group by 1
),

ml as (
    select
        id_contrato,
        anomaly_score,
        top_features,
        model_version,
        percent_rank() over (order by anomaly_score) as percentil_ml
    from {{ source('ml', 'contract_scores') }}
    where id_contrato in (select id_contrato from contratos)
),

puntuado as (
    select
        c.*,
        coalesce(b.n_banderas, 0) as n_banderas,
        coalesce(b.puntos_banderas, 0) as puntos_banderas,
        coalesce(b.banderas, '[]'::jsonb) as banderas,
        m.anomaly_score,
        m.percentil_ml,
        m.top_features,
        m.model_version,
        round(
            {{ var('peso_banderas') }} * least(coalesce(b.puntos_banderas, 0), 100)
            + {{ var('peso_anomalia') }} * coalesce(m.percentil_ml, 0)
        )::int as puntaje
    from contratos as c
    left join banderas as b using (id_contrato)
    left join ml as m using (id_contrato)
)

select
    *,
    case
        when puntaje >= {{ var('umbral_alto') }} then 'alto'
        when puntaje >= {{ var('umbral_medio') }} then 'medio'
        else 'bajo'
    end as nivel_riesgo
from puntuado
