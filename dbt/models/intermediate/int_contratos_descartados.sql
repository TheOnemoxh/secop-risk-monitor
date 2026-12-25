select
    id_contrato,
    nit_entidad,
    fecha_firma,
    modalidad,
    valor,
    motivo_descarte
from {{ ref('int_contratos_validados') }}
where motivo_descarte is not null
