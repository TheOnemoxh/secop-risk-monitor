select
    id_contrato,
    'un_oferente' as bandera,
    'Una sola oferta en ' || lower(modalidad_grupo) as detalle
from {{ ref('int_contratos_enriquecidos') }}
where exige_pluralidad and oferentes = 1
