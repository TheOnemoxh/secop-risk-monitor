-- Materialized: three models read it, and as a view the seed join ran three times.
{{ config(materialized='table', indexes=[{'columns': ['id_contrato']}]) }}

-- Contracts inside the analysis window, with their modality group and a reason
-- when the row cannot be analysed. Rows with a reason are reported by the
-- data-quality page instead of silently dropped.
with contratos as (
    select * from {{ ref('stg_secop__contratos') }}
    where fecha_firma >= '{{ var("window_start") }}'::date
),

modalidades as (
    select * from {{ ref('modalidades') }}
)

select
    c.*,
    coalesce(m.modalidad_grupo, 'Otra') as modalidad_grupo,
    coalesce(m.es_competitiva, false) as es_competitiva,
    coalesce(m.exige_pluralidad, false) as exige_pluralidad,
    case
        when c.fecha_firma > current_date + 1 then 'Fecha de firma en el futuro'
        when c.valor is null then 'Valor no numérico'
        when c.valor <= 0 then 'Valor en cero o negativo'
        -- 100 billones (1e14 COP, a sixth of the 2026 national budget of about 546
        -- billones) in a single contract is a typo, not a purchase.
        when c.valor > 1e14 then 'Valor implausible (más de 100 billones)'
        when c.nit_entidad is null then 'Entidad sin NIT'
        when c.documento_proveedor is null then 'Proveedor sin documento'
    end as motivo_descarte
from contratos as c
left join modalidades as m on c.modalidad = m.modalidad
