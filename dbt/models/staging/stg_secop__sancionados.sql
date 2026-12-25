-- Supplier of each sanctioned contract, looked up by contract id. The sanctions
-- register only carries an internal platform code for the supplier.
with source as (
    select
        record_key,
        payload
    from {{ source('secop', 'secop_sancionados') }}
)

select
    record_key as id_contrato,
    {{ supplier_document(json_text('tipodocproveedor'), json_text('documento_proveedor')) }} as documento_proveedor,
    {{ supplier_is_person(json_text('tipodocproveedor'), json_text('documento_proveedor'), json_text('proveedor_adjudicado')) }} as es_persona_natural,
    {{ json_text('proveedor_adjudicado') }} as nombre_proveedor
from source
