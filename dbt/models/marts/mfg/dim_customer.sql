-- Individual customers carry no name, street or postal code (masked on load).
select
    a.KUNNR                                            as customer_id,
    case a.KTOKD when 'ZSTR' then 'Store' else 'Individual' end as customer_type,
    nullif(concat_ws('', coalesce(a.NAME1, ''), coalesce(a.NAME2, '')), '')        as store_name,
    a.ORT01                                            as city,
    a.REGIO                                            as region,
    a.LAND1                                            as country,
    h.territory,
    h.latitude,
    h.longitude
from {{ source('raw_mfg', 'sap_kna1') }} a
left join {{ source('raw_mfg', 'hist_customer') }} h
    on lpad(cast(h.customer_id as varchar), 10, '0') = a.KUNNR
