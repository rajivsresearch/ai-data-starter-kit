{{ config(materialized='view', alias='Latest_Openrouter_Rankings') }}

with latest_rankings as (
    select
        snapshot_pulled_at as snapshot_date,
        split_part(model_permaslug, '/', 1) as company_name,
        regexp_replace(nullif(split_part(model_permaslug, '/', 2), ''), '-[^-]*$', '') as model_name,
        rank,
        total_tokens
    from {{ ref('load_rankings') }}
    where snapshot_pulled_at = (
        select max(snapshot_pulled_at)
        from {{ ref('load_rankings') }}
    )
    and nullif(split_part(model_permaslug, '/', 2), '') is not null
    and date in (select max(date) from {{ ref('load_rankings') }})
)

select
    rankings.snapshot_date,
    rankings.company_name,
    rankings.model_name,
    rankings.rank,
    rankings.total_tokens,
    prices.input_modality,
    prices.output_modality,
    prices.context_length,
    prices.input_usd_per_1m,
    prices.output_usd_per_1m,
    prices.cache_read_usd_per_1m,
    prices.cache_write_usd_per_1m
from latest_rankings as rankings
inner join latest_prices as prices
    on rankings.model_name = split_part(prices.model_id, '/', 2)