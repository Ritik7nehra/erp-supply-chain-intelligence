select
    *,
    end_date <= due_date  as finished_on_time
from {{ ref('stg_work_order') }}
