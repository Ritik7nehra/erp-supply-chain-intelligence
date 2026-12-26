-- One row per item, store and day, about 60 million rows. d_1942 onwards is the
-- 28-day holdout that no model may train on.
--
-- Incremental: the first build loads the history and whatever has arrived; a later
-- run reads only the arriving table and appends days after the newest one held.
-- `--vars '{arrived_through: 1955}'` stands in for "only this much has arrived".
{{ config(materialized='incremental', incremental_strategy='append') }}

with long as (
{%- if is_incremental() %}
    select * from {{ ref('stg_sales_arriving') }}
    where day_index <= {{ var('arrived_through') }}
      and day_index > (select max(day_index) from {{ this }})
{%- else %}
    select * from {{ ref('stg_sales_history') }}
    union all
    select * from {{ ref('stg_sales_arriving') }}
    where day_index <= {{ var('arrived_through') }}
{%- endif %}
)
select
    item_id,
    store_id,
    day_index,
    units,
    day_index > 1941  as is_holdout
from long
order by store_id, item_id, day_index
