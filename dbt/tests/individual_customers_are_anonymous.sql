select customer_id from {{ ref('dim_customer') }}
where customer_type = 'Individual' and store_name is not null
union all
select KUNNR from {{ source('raw_mfg', 'sap_kna1') }}
where KTOKD = 'ZCON' and coalesce(NAME1, NAME2, STRAS, PSTLZ) is not null
union all
select cast(customer_id as varchar) from {{ source('raw_mfg', 'hist_customer') }}
where customer_type = 'PERSON' and coalesce(name, account_no, address_line1, postal_code) is not null
