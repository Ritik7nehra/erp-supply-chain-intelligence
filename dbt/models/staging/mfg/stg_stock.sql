select
    MATNR  as material_id,
    LGORT  as storage_location,
    LABST  as quantity
from {{ source('raw_mfg', 'sap_mard') }}
