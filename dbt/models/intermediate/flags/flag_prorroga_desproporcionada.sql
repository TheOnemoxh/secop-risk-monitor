select
    id_contrato,
    'prorroga_desproporcionada' as bandera,
    dias_adicionados::text || ' días adicionados sobre ' || duracion_dias::text || ' de duración original' as detalle
from {{ ref('int_contratos_enriquecidos') }}
where duracion_dias > 0 and dias_adicionados > 0.5 * duracion_dias
