-- The supplier takes more than 30% of an entity's yearly contracted value.
select
    c.id_contrato,
    'concentracion' as bandera,
    'El proveedor recibe el ' || round(100 * p.participacion)::text || ' % del valor contratado por la entidad en '
    || c.anio::text as detalle
from {{ ref('int_contratos_enriquecidos') }} as c
inner join {{ ref('int_participacion_proveedor') }} as p
    on c.nit_entidad = p.nit_entidad and c.anio = p.anio and c.proveedor_id = p.proveedor_id
where
    p.contratos_entidad >= {{ var('min_entity_contracts_per_year') }}
    and p.participacion > 0.30
