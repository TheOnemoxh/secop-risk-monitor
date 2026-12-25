{#
  Cleaning helpers for SECOP payloads. Every raw value is text inside a JSONB
  payload; these macros turn it into typed columns without ever failing the
  model: a value that does not parse becomes NULL instead of breaking the run.
  dbt/tests/macro_cases.sql pins their behaviour on edge cases.
#}

{% macro json_text(col) -%}
    nullif(nullif(nullif(nullif(trim(payload ->> '{{ col }}'), ''), 'No Definido'), 'No definido'), 'NO DEFINIDO')
{%- endmacro %}

{% macro to_numeric(expr) -%}
    case when ({{ expr }}) ~ '^\s*-?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?\s*$' then trim({{ expr }})::numeric end
{%- endmacro %}

{# at most 18 digits: anything longer would overflow bigint and stop the build #}
{% macro to_int(expr) -%}
    case when ({{ expr }}) ~ '^\s*-?[0-9]{1,18}(\.0+)?\s*$' then trim({{ expr }})::numeric::bigint end
{%- endmacro %}

{# pg_input_is_valid (PostgreSQL 16) rejects '2024-02-30' or '2024-13-01' instead of failing the cast #}
{% macro to_ts(expr) -%}
    case when pg_input_is_valid({{ expr }}, 'timestamp') then ({{ expr }})::timestamp end
{%- endmacro %}

{#
  The process link arrives as a JSON object {"url": ...} inside the text payload.
  Keep it only when it parses and points to the official portal over https: the
  dashboard turns it into a link.
#}
{% macro secop_url(expr) -%}
    case
        when pg_input_is_valid({{ expr }}, 'jsonb')
            and ({{ expr }})::jsonb ->> 'url' ~ '^https://([a-z0-9-]+\.)*secop\.gov\.co(/|$)'
            then ({{ expr }})::jsonb ->> 'url'
    end
{%- endmacro %}

{#
  Declared duration ("6 Mes(es)", "2 Año(s)", "15 Dia(s)") in days. Five digits at
  most, so a typo such as '99999999999 Dia(s)' becomes NULL instead of an
  integer overflow.
#}
{% macro duration_days(expr) -%}
    case
        when ({{ expr }}) ~ '^[0-9]{1,5} Dia' then split_part({{ expr }}, ' ', 1)::int
        when ({{ expr }}) ~ '^[0-9]{1,5} Mes' then split_part({{ expr }}, ' ', 1)::int * 30
        when ({{ expr }}) ~ '^[0-9]{1,4} A' then split_part({{ expr }}, ' ', 1)::int * 365
        when ({{ expr }}) ~ '^[0-9]{1,5} Hora' then 1
        when ({{ expr }}) ~ '^[0-9]{1,5} Semana' then split_part({{ expr }}, ' ', 1)::int * 7
    end
{%- endmacro %}

{% macro to_bool(expr) -%}
    case lower(trim({{ expr }})) when 'si' then true when 'sí' then true when 'yes' then true
        when 'true' then true when 'no' then false when 'false' then false end
{%- endmacro %}

{% macro digits(expr) -%}
    nullif(regexp_replace(coalesce({{ expr }}, ''), '[^0-9]', '', 'g'), '')
{%- endmacro %}

{#
  Colombian NIT: 9 digits plus a check digit. SECOP stores some NITs with the
  check digit appended (10 digits starting with 8 or 9) and some without; drop it
  so both spellings join.
#}
{% macro normalize_nit(expr) -%}
    case
        when length({{ digits(expr) }}) = 10 and left({{ digits(expr) }}, 1) in ('8', '9')
            then left({{ digits(expr) }}, 9)
        else {{ digits(expr) }}
    end
{%- endmacro %}

{# UNSPSC code 'V1.80111600' -> '80111600'; 'UNSPECIFIED' -> NULL #}
{% macro unspsc(expr) -%}
    case when ({{ expr }}) ~ '[0-9]{8}' then substring({{ expr }} from '([0-9]{8})') end
{%- endmacro %}

{# Spelling variants such as 'terminado' / 'Terminado' -> 'Terminado' #}
{% macro capitalize_first(expr) -%}
    upper(left(trim({{ expr }}), 1)) || lower(substr(trim({{ expr }}), 2))
{%- endmacro %}

{% macro days_between(later, earlier) -%}
    (extract(epoch from ({{ later }} - {{ earlier }})) / 86400.0)
{%- endmacro %}

{# Supplier identity, shared by contracts and the sanctioned-contract lookup. #}
{% macro supplier_document(tipo, documento) -%}
    case
        when {{ tipo }} = 'NIT' then {{ normalize_nit(documento) }}
        else {{ digits(documento) }}
    end
{%- endmacro %}

{#
  Is the supplier a natural person? Decides what gets masked, so it errs on the
  side of privacy:
  * a cédula de ciudadanía is always a person;
  * a NIT is a company when it has the company shape (9 digits starting with 8
    or 9), otherwise it is a person's NIT built on their cédula;
  * any other document (passport, cédula de extranjería, 'Otro') is a person
    unless the name carries a legal-entity form: foreign companies often register
    with those documents.
#}
{% macro supplier_is_person(tipo, documento, nombre) -%}
    (
        case
            when coalesce({{ tipo }}, '') ilike 'c_dula de ciudadan%' then true
            when {{ tipo }} = 'NIT' then coalesce({{ normalize_nit(documento) }}, '') !~ '^[89][0-9]{8}$'
            when coalesce({{ nombre }}, '') ~* {{ company_name_pattern() }} then false
            else true
        end
    )
{%- endmacro %}

{% macro company_name_pattern() -%}
    '(\m(s\.?\s?a\.?\s?s|s\.?\s?a|ltda|inc|llc|gmbh|corp|ltd|limited|s\.?\s?l|e\.?\s?s\.?\s?p|sas|plc|co|ut)\.?\M|consorcio|uni[oó]n temporal|fundaci[oó]n|asociaci[oó]n|corporaci[oó]n|cooperativa|sociedad|compa[nñ][ií]a|empresa|universidad|instituto|ministerio|municipio|alcald[ií]a|gobernaci[oó]n|hospital|e\.\s?s\.\s?e\.?|superintendencia|agencia nacional)'
{%- endmacro %}
