{{ config(indexes=[{'columns': ['id_contrato']}]) }}

-- One row per contract and red flag.
{% set flags = [
    'flag_un_oferente', 'flag_proveedor_sancionado', 'flag_valor_atipico',
    'flag_fraccionamiento', 'flag_prorroga_desproporcionada', 'flag_plazo_corto',
    'flag_concentracion', 'flag_ley_garantias', 'flag_fechas_incoherentes',
] %}

with banderas as (
    {% for f in flags %}
        select
            id_contrato,
            bandera,
            detalle
        from {{ ref(f) }}
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
)

select
    b.id_contrato,
    b.bandera,
    d.nombre,
    d.severidad,
    d.puntos,
    b.detalle
from banderas as b
inner join {{ ref('banderas') }} as d on b.bandera = d.codigo
