select
    lpad(cast(customer_id as varchar), 10, '0')  as customer_id,
    territory,
    latitude,
    longitude
from {{ source('raw_mfg', 'hist_customer') }}
