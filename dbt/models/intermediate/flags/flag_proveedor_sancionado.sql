-- The supplier had a confirmed fine or penalty clause in the years before this
-- contract was signed (var sancion_vigencia_anios, 3 by default: the inhabilidad
-- for repeated breaches in Ley 1474 de 2011, art. 90, lasts three years). Older
-- incidents no longer flag every later contract.
-- The sanction names the contract it punished; that contract tells us who the
-- supplier is (same document and same kind of person).
with sanciones as (
    select
        s.tipo_sancion,
        s.fecha_evento,
        s.nombre_entidad,
        l.documento_proveedor,
        l.es_persona_natural
    from {{ ref('stg_secop__sanciones') }} as s
    inner join {{ ref('stg_secop__sancionados') }} as l on s.id_contrato = l.id_contrato
    where s.es_confirmada and l.documento_proveedor is not null
)

select distinct on (c.id_contrato)
    c.id_contrato,
    'proveedor_sancionado' as bandera,
    s.tipo_sancion || ' del ' || to_char(s.fecha_evento, 'YYYY-MM-DD') || ' impuesta por '
    || coalesce(s.nombre_entidad, 'otra entidad') as detalle
from {{ ref('int_contratos_enriquecidos') }} as c
inner join sanciones as s
    on
        c.documento_proveedor = s.documento_proveedor
        and c.es_persona_natural = s.es_persona_natural
        and c.fecha_firma > s.fecha_evento
        and c.fecha_firma <= s.fecha_evento + interval '{{ var("sancion_vigencia_anios") }} years'
order by c.id_contrato, s.fecha_evento desc
