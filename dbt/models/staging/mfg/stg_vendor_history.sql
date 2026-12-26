-- What the SAP vendor table does not carry: location on a map and purchasing ratings.
select
    lpad(cast(vendor_id as varchar), 10, '0')  as vendor_id,
    latitude,
    longitude,
    credit_rating,
    preferred                                  as is_preferred
from {{ source('raw_mfg', 'hist_vendor') }}
