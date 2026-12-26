{# Turns a wide M5 sales table (one column per day, d_1, d_2, ...) into one row per series and day.
   Snowflake needs every column named; DuckDB can match them by pattern. #}
{% macro unpivot_days(source_name, table_name, first, last) %}
with long as (
{%- if target.type == 'snowflake' %}
    select item_id, store_id, d, units
    from {{ source(source_name, table_name) }}
    unpivot (units for d in (
        {%- for day in range(first, last + 1) %}d_{{ day }}{{ ', ' if not loop.last }}{% endfor %}))
{%- else %}
    unpivot (
        select item_id, store_id, columns('^d_[0-9]+$') from {{ source(source_name, table_name) }}
    ) on columns('^d_[0-9]+$') into name d value units
{%- endif %}
)
select
    item_id,
    store_id,
    cast(substr(d, 3) as smallint)  as day_index,
    cast(units as smallint)         as units
from long
{% endmacro %}
