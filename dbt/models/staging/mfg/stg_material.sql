-- One row per material, joined back together from the SAP views.
select
    a.MATNR                       as material_id,
    a.BISMT                       as legacy_item_number,
    t.MAKTX                       as description,
    a.MTART                       as material_type,
    a.MATKL                       as material_group,
    a.MEINS                       as base_uom,
    a.BRGEW                       as gross_weight,
    a.GEWEI                       as weight_uom,
    a.LVORM = 'X'                 as is_flagged_for_deletion,
    c.BESKZ                       as procurement_type,
    c.MINBE                       as reorder_point,
    c.EISBE                       as safety_stock,
    c.DZEIT                       as days_to_make,
    c.PLIFZ                       as vendor_lead_days,
    v.STPRS                       as standard_cost,
    p.KBETR                       as list_price
from {{ source('raw_mfg', 'sap_mara') }} a
left join {{ source('raw_mfg', 'sap_makt') }} t on t.MATNR = a.MATNR and t.SPRAS = 'E'
left join {{ source('raw_mfg', 'sap_marc') }} c on c.MATNR = a.MATNR
left join {{ source('raw_mfg', 'sap_mbew') }} v on v.MATNR = a.MATNR
left join {{ source('raw_mfg', 'sap_konp') }} p on p.MATNR = a.MATNR and p.KSCHL = 'PR00'
