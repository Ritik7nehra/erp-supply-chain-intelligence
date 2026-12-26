-- True of this sample, and the reason no on-time KPI is published. If this ever
-- warns, the data can tell late from on time and the KPI is worth adding back.
{{ config(severity='warn') }}
select 'sales' as source, so_line_id as line_id from {{ ref('fct_sales_order_line') }} where not shipped_on_time
union all
select 'purchases', po_line_id from {{ ref('fct_purchase_order_line') }} where is_complete and not shipped_on_time
