-- One row per item, store and day. d_1942 onwards is the 28-day holdout that no
-- model may train on.
{% if target.type == 'snowflake' %}
with long as (
{%- for table, first, last in [('sales_wide', 1, 1941), ('sales_holdout_wide', 1942, 1969)] %}
    select item_id, store_id, d, units
    from {{ source('raw_retail', table) }}
    unpivot (units for d in (
        {%- for day in range(first, last + 1) %}d_{{ day }}{{ ', ' if not loop.last }}{% endfor %}))
    {% if not loop.last %}union all{% endif %}
{%- endfor %}
)
{% else %}
with long as (
    unpivot (
        select item_id, store_id, columns('^d_[0-9]+$') from {{ source('raw_retail', 'sales_wide') }}
    ) on columns('^d_[0-9]+$') into name d value units
    union all
    unpivot (
        select item_id, store_id, columns('^d_[0-9]+$') from {{ source('raw_retail', 'sales_holdout_wide') }}
    ) on columns('^d_[0-9]+$') into name d value units
)
{% endif %}
select
    long.item_id,
    long.store_id,
    cast(substr(long.d, 3) as smallint)  as day_index,
    cast(long.units as smallint)         as units,
    cast(substr(long.d, 3) as smallint) > 1941 as is_holdout
from long
order by store_id, item_id, day_index
