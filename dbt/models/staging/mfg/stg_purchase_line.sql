select
    l.po_line_id,
    h.po_id                                        as purchase_order_id,
    lpad(cast(l.item_id as varchar), 18, '0')      as material_id,
    lpad(cast(h.vendor_id as varchar), 10, '0')    as vendor_id,
    h.status,
    h.order_date,
    h.ship_date,
    l.due_date,
    l.qty                                          as quantity,
    l.unit_price,
    l.line_total                                   as amount,
    l.received_qty,
    l.rejected_qty
from {{ source('raw_mfg', 'hist_po_line') }} l
join {{ source('raw_mfg', 'hist_po_header') }} h using (po_id)
