-- Materialized so the window function runs once, not in every downstream model and test.
{{ config(materialized='table', indexes=[{'columns': ['id_contrato']}]) }}

-- The process behind each contract. A portfolio (id_portafolio) can hold several
-- processes or lots; prefer the one that names the contract, then the awarded
-- one, then the one awarded to the same supplier, then the latest.
with contratos as (
    select
        id_contrato,
        id_portafolio,
        documento_proveedor
    from {{ ref('int_contratos_validados') }}
    where motivo_descarte is null and id_portafolio is not null
),

candidatos as (
    select
        c.id_contrato,
        p.id_proceso,
        p.publicado_en,
        p.cierre_ofertas_en,
        p.adjudicado_en,
        p.precio_base,
        p.oferentes,
        p.proveedores_invitados,
        p.proveedores_manifestaron,
        p.estado_proceso,
        row_number() over (
            partition by c.id_contrato
            order by
                (p.id_contrato = c.id_contrato) desc nulls last,
                p.adjudicado desc,
                (p.nit_proveedor_adjudicado = c.documento_proveedor) desc nulls last,
                p.publicado_en desc nulls last,
                p.id_proceso
        ) as rn
    from contratos as c
    inner join {{ ref('stg_secop__procesos') }} as p on c.id_portafolio = p.id_portafolio
)

select
    id_contrato,
    id_proceso,
    publicado_en,
    cierre_ofertas_en,
    adjudicado_en,
    precio_base,
    oferentes,
    proveedores_invitados,
    proveedores_manifestaron,
    estado_proceso
from candidatos
where rn = 1
