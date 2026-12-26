select
    v.vendor_id,
    v.vendor_name,
    v.city,
    v.region,
    v.country,
    v.is_blocked,
    h.latitude,
    h.longitude,
    h.credit_rating,
    h.is_preferred
from {{ ref('stg_vendor') }} v
left join {{ ref('stg_vendor_history') }} h using (vendor_id)
