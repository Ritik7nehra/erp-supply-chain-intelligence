-- The mart must not gain or lose stock on the way from the loaded table.
with mart as (select sum(quantity) as q from {{ ref('fct_inventory') }}),
     loaded as (select sum(LABST) as q from {{ source('raw_mfg', 'sap_mard') }})
select mart.q as mart_quantity, loaded.q as loaded_quantity
from mart, loaded
where abs(mart.q - loaded.q) > 0.001
