select * from {{ ref('fct_inventory') }} where quantity < 0
