{{ config(materialized='table', alias='Openrouter_Rankings') }}

select *
from read_parquet('../data/parquet/openrouter_rankings_2026-10-09_2026-11-07.parquet')