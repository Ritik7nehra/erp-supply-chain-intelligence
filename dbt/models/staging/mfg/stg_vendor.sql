select
    LIFNR                                                            as vendor_id,
    concat_ws('', coalesce(NAME1, ''), coalesce(NAME2, ''))          as vendor_name,
    ORT01                                                            as city,
    REGIO                                                            as region,
    LAND1                                                            as country,
    SPERR = 'X'                                                      as is_blocked
from {{ source('raw_mfg', 'sap_lfa1') }}
