select
    l.so_line_id,
    h.so_id                                         as sales_order_id,
    lpad(cast(l.item_id as varchar), 18, '0')       as material_id,
    lpad(cast(h.customer_id as varchar), 10, '0')   as customer_id,
    h.territory_id,
    h.order_date,
    h.due_date,
    h.ship_date,
    h.is_online,
    l.qty                                           as quantity,
    l.unit_price,
    l.discount,
    l.line_total                                    as net_amount
from {{ source('raw_mfg', 'hist_so_line') }} l
join {{ source('raw_mfg', 'hist_so_header') }} h using (so_id)
