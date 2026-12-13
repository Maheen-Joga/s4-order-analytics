with f as (
    select * from {{ ref('int_order_item_fulfilment') }}
),
o as (
    select * from {{ ref('stg_s4__sales_orders') }}
),
fx as (
    select * from {{ ref('fx_rates') }}
)
select
    f.order_item_key,
    f.sales_order,
    f.item,
    o.customer_id,
    o.sales_org,
    o.created_on,
    date_trunc('month', o.created_on)::date                  as order_month,
    o.requested_delivery_on,
    o.is_rejected,
    f.material,
    f.ordered_qty,
    f.delivered_qty,
    f.currency,
    f.net_amount,
    round(f.net_amount * fx.eur_per_unit, 2)                 as net_amount_eur,
    round(f.billed_amount * fx.eur_per_unit, 2)              as billed_amount_eur,
    f.delivery_count,
    f.first_goods_issue_on,
    f.last_goods_issue_on,
    f.last_billed_on,
    f.is_fully_delivered,
    f.is_fully_billed,
    f.is_fully_delivered and f.last_goods_issue_on <= o.requested_delivery_on   as is_on_time,
    case when f.is_fully_delivered then f.last_goods_issue_on - o.requested_delivery_on end as days_late
from f
join o using (sales_order)
left join fx
  on fx.currency = f.currency
 and fx.month = date_trunc('month', o.created_on)::date
