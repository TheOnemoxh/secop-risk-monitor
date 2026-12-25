-- Buying entities. Name and location come from their most recent contract.
select distinct on (nit_entidad)
    nit_entidad,
    nombre_entidad,
    departamento,
    ciudad,
    orden,
    sector
from {{ ref('int_contratos_enriquecidos') }}
order by nit_entidad, fecha_firma desc, id_contrato desc
