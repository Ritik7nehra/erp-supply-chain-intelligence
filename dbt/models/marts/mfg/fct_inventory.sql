select
    d.MATNR                          as material_id,
    d.LGORT                          as storage_location,
    l.name                           as storage_location_name,
    d.LABST                          as quantity,
    d.LABST * m.standard_cost        as stock_value
from {{ source('raw_mfg', 'sap_mard') }} d
left join {{ ref('dim_material') }} m on m.material_id = d.MATNR
left join {{ source('raw_mfg', 'hist_location') }} l on 'L' || lpad(cast(l.location_id as varchar), 3, '0') = d.LGORT
