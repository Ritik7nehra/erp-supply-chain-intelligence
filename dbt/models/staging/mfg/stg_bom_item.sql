select
    m.MATNR   as parent_material_id,
    p.IDNRK   as component_material_id,
    p.MENGE   as quantity_per,
    p.MEINS   as uom,
    p.DATUV   as valid_from,
    p.DATUB   as valid_to
from {{ source('raw_mfg', 'sap_stpo') }} p
join {{ source('raw_mfg', 'sap_mast') }} m using (STLNR)
