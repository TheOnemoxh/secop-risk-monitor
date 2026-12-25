-- Three or more direct / minimum-value contracts from the same entity to the same
-- supplier in the same UNSPSC family inside a 30-day window. Every contract that
-- falls in such a window is flagged.
with candidatos as (
    select
        id_contrato,
        nit_entidad,
        proveedor_id,
        familia_unspsc,
        fecha_firma,
        valor
    from {{ ref('int_contratos_enriquecidos') }}
    where modalidad_grupo in ('Contratación directa', 'Mínima cuantía') and familia_unspsc is not null
),

-- For each contract, the window that ends on its signing date: how many
-- contracts of the same group fall in the previous 30 days. A range frame does
-- it in one sorted pass per group instead of a self-join that grows with the
-- square of the group size.
ventanas as (
    select
        id_contrato,
        nit_entidad,
        proveedor_id,
        familia_unspsc,
        fecha_firma,
        count(*) over w as contratos_en_ventana,
        sum(valor) over w as valor_ventana
    from candidatos
    window w as (
        partition by nit_entidad, proveedor_id, familia_unspsc
        order by fecha_firma
        range between interval '29 days' preceding and current row
    )
),

-- Windows of three or more; every member of such a window is flagged, with the
-- largest window it belongs to.
grandes as (
    select * from ventanas where contratos_en_ventana >= 3
),

miembros as (
    select
        c.id_contrato,
        g.contratos_en_ventana,
        g.valor_ventana
    from grandes as g
    inner join candidatos as c
        on
            g.nit_entidad = c.nit_entidad
            and g.proveedor_id = c.proveedor_id
            and g.familia_unspsc = c.familia_unspsc
            and c.fecha_firma between g.fecha_firma - 29 and g.fecha_firma
)

select distinct on (id_contrato)
    id_contrato,
    'fraccionamiento' as bandera,
    contratos_en_ventana::text || ' contratos al mismo proveedor en 30 días por $'
    || to_char(valor_ventana, 'FM999G999G999G999') as detalle
from miembros
order by id_contrato, contratos_en_ventana desc
