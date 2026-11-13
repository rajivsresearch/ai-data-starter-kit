{{ config(materialized='view', alias='Latest_Openrouter_Rankings') }}

select
    snapshot_pulled_at as snapshot_date,
    split_part(model_permaslug, '/', 1) as company_name,
    nullif(split_part(model_permaslug, '/', 2), '') as model_name,
    rank,
    total_tokens
from {{ ref('load_rankings') }}
where snapshot_pulled_at = (
    select max(snapshot_pulled_at)
    from {{ ref('load_rankings') }}
)
and model_name is not null
and date in (select max(date) from {{ ref('load_rankings') }})