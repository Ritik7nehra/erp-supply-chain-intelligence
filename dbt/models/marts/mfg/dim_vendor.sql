select
    a.LIFNR                      as vendor_id,
    concat_ws('', coalesce(a.NAME1, ''), coalesce(a.NAME2, '')) as vendor_name,
    a.ORT01                      as city,
    a.REGIO                      as region,
    a.LAND1                      as country,
    a.SPERR = 'X'                as is_blocked,
    h.latitude,
    h.longitude,
    h.credit_rating,
    h.preferred                  as is_preferred
from {{ source('raw_mfg', 'sap_lfa1') }} a
left join {{ source('raw_mfg', 'hist_vendor') }} h
    on lpad(cast(h.vendor_id as varchar), 10, '0') = a.LIFNR
