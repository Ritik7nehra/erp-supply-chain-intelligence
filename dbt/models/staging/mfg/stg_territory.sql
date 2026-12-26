select territory_id, territory, country, region_group
from {{ source('raw_mfg', 'ref_territory') }}
