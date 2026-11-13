{{ config(materialized='table', alias='Openrouter_Rankings_30days') }}

with latest_file as (
    select file
    from glob('../data/parquet/openrouter_rankings_*.parquet')
    order by regexp_extract(
        file,
        'openrouter_rankings_[0-9]{4}-[0-9]{2}-[0-9]{2}_([0-9]{4}-[0-9]{2}-[0-9]{2})[.]parquet$',
        1
    ) desc
    limit 1
)

select * exclude (filename)
from read_parquet('../data/parquet/openrouter_rankings_*.parquet', filename = true)
where filename = (select file from latest_file)