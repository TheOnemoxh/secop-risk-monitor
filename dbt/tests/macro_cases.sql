-- Edge cases for the cleaning macros (TST-04). Each row applies a macro to an
-- input and states the expected output; the test returns the rows that differ.
-- The masking of natural persons depends on supplier_is_person, so its cases
-- are the ones that matter most.
with cases as (
    select * from (
        values
            -- macro, input, second input, third input, expected
            ('normalize_nit', '900.123.456-7', null, null, '900123456'),
            ('normalize_nit', '900123456', null, null, '900123456'),
            ('normalize_nit', '1020304050', null, null, '1020304050'),
            ('supplier_document', 'NIT', '890.900.608-9', null, '890900608'),
            ('supplier_document', 'Cédula de Ciudadanía', '1.020.304.050', null, '1020304050'),
            ('supplier_is_person', 'NIT', '900123456', 'ACME S.A.S.', 'false'),
            ('supplier_is_person', 'NIT', '1020304050', 'JUAN PÉREZ', 'true'),
            ('supplier_is_person', 'NIT', '71234567', 'MARÍA GÓMEZ', 'true'),
            ('supplier_is_person', 'Cédula de Ciudadanía', '1020304050', 'CONSORCIO PEREZ', 'true'),
            ('supplier_is_person', 'Cédula de Extranjería', '456789', 'ANA SILVA', 'true'),
            ('supplier_is_person', 'Pasaporte', 'X123', 'SIEMENS GMBH', 'false'),
            ('supplier_is_person', 'Otro', '123', 'GLOBAL SUPPLY LLC', 'false'),
            ('supplier_is_person', 'Otro', '123', 'UNIÓN TEMPORAL VÍAS 2025', 'false'),
            ('supplier_is_person', 'Otro', '899999239', 'INSTITUTO COLOMBIANO DE BIENESTAR FAMILIAR', 'false'),
            ('supplier_is_person', 'Otro', '123', 'UT MIRAFLORES 2026', 'false'),
            ('supplier_is_person', 'No Definido', null, null, 'true'),
            ('to_numeric', '1.5e3', null, null, '1500'),
            ('to_numeric', ' 42 ', null, null, '42'),
            ('to_numeric', '12,5', null, null, null),
            ('to_int', '7.000', null, null, '7'),
            ('to_int', '99999999999999999999', null, null, null),
            ('to_bool', 'Sí', null, null, 'true'),
            ('to_bool', 'No', null, null, 'false'),
            ('to_bool', 'quizás', null, null, null),
            ('to_ts', '2024-02-29T10:00:00.000', null, null, '2024-02-29 10:00:00'),
            ('to_ts', '2024-02-30T00:00:00.000', null, null, null),
            ('to_ts', '2024-13-01', null, null, null),
            ('unspsc', 'V1.80111600', null, null, '80111600'),
            ('unspsc', 'UNSPECIFIED', null, null, null),
            ('duration_days', '6 Mes(es)', null, null, '180'),
            ('duration_days', '1 Año(s)', null, null, '365'),
            ('duration_days', '3 Semana(s)', null, null, '21'),
            ('duration_days', '99999999999 Dia(s)', null, null, null),
            ('secop_url', '{"url": "https://community.secop.gov.co/Public/X"}', null, null, 'https://community.secop.gov.co/Public/X'),
            ('secop_url', '{"url": "javascript:alert(1)"}', null, null, null),
            ('secop_url', '{"url": "https://secop.gov.co.evil.example/x"}', null, null, null),
            ('secop_url', 'https://community.secop.gov.co/plain-text', null, null, null)
    ) as t (macro, a, b, c, expected)
),

results as (
    select
        macro,
        a,
        b,
        c,
        expected,
        case macro
            when 'normalize_nit' then {{ normalize_nit('a') }}
            when 'supplier_document' then {{ supplier_document('a', 'b') }}
            when 'supplier_is_person' then ({{ supplier_is_person('a', 'b', 'c') }})::text
            when 'to_numeric' then ({{ to_numeric('a') }})::text
            when 'to_int' then ({{ to_int('a') }})::text
            when 'to_bool' then ({{ to_bool('a') }})::text
            when 'to_ts' then ({{ to_ts('a') }})::text
            when 'unspsc' then {{ unspsc('a') }}
            when 'duration_days' then ({{ duration_days('a') }})::text
            when 'secop_url' then {{ secop_url('a') }}
        end as actual
    from cases
)

select *
from results
where actual is distinct from expected
