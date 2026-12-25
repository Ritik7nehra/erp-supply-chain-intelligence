select
    WorkOrderID                                          as work_order_id,
    lpad(cast(ProductID as varchar), 18, '0')            as material_id,
    OrderQty                                             as order_qty,
    cast(ScrappedQty as bigint)                          as scrapped_qty,
    cast(StartDate as date)                              as start_date,
    cast(EndDate as date)                                as end_date,
    cast(DueDate as date)                                as due_date,
    cast(EndDate as date) <= cast(DueDate as date)       as finished_on_time
from {{ source('raw_mfg', 'hist_work_order') }}
