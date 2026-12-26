select
    'L' || lpad(cast(location_id as varchar), 3, '0')  as storage_location,
    name                                               as storage_location_name
from {{ source('raw_mfg', 'hist_location') }}
