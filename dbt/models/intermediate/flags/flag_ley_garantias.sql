select
    c.id_contrato,
    'ley_garantias' as bandera,
    'Contratación directa firmada durante la Ley de Garantías (' || g.eleccion || ')' as detalle
from {{ ref('int_contratos_enriquecidos') }} as c
inner join {{ ref('periodos_ley_garantias') }} as g
    on c.fecha_firma between g.inicio and g.fin
where c.modalidad_grupo = 'Contratación directa'
