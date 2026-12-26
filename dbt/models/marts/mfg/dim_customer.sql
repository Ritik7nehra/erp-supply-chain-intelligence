select
    c.customer_id,
    c.customer_type,
    c.store_name,
    c.city,
    c.region,
    c.country,
    h.territory,
    h.latitude,
    h.longitude
from {{ ref('stg_customer') }} c
left join {{ ref('stg_customer_history') }} h using (customer_id)
