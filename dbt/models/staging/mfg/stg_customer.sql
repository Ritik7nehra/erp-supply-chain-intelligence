-- Individual customers carry no name, street or postal code (masked on load).
select
    KUNNR                                                                        as customer_id,
    case KTOKD when 'ZSTR' then 'Store' else 'Individual' end                    as customer_type,
    nullif(concat_ws('', coalesce(NAME1, ''), coalesce(NAME2, '')), '')          as store_name,
    ORT01                                                                        as city,
    REGIO                                                                        as region,
    LAND1                                                                        as country
from {{ source('raw_mfg', 'sap_kna1') }}
