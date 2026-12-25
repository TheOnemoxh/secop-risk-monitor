select
    id_contrato,
    'fechas_incoherentes' as bandera,
    case
        when fecha_fin < fecha_inicio then 'Termina antes de empezar'
        else 'Firmado antes de publicar el proceso'
    end as detalle
from {{ ref('int_contratos_enriquecidos') }}
where
    fecha_fin < fecha_inicio
    or (publicado_en is not null and firmado_en < publicado_en - interval '1 day')
