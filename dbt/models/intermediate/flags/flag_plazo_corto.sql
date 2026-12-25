select
    id_contrato,
    'plazo_corto' as bandera,
    replace(round(dias_para_ofertar::numeric, 1)::text, '.', ',') || ' días para presentar ofertas' as detalle
from {{ ref('int_contratos_enriquecidos') }}
where exige_pluralidad and dias_para_ofertar >= 0 and dias_para_ofertar < 5
