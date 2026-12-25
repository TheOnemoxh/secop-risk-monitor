select
    d::date as fecha,
    extract(year from d)::int as anio,
    extract(month from d)::int as mes,
    date_trunc('month', d)::date as mes_inicio,
    extract(quarter from d)::int as trimestre,
    extract(isodow from d)::int as dia_semana,
    extract(isodow from d) in (6, 7) as es_fin_de_semana
from generate_series('{{ var("window_start") }}'::date, (current_date + interval '1 year')::date, interval '1 day') as d
