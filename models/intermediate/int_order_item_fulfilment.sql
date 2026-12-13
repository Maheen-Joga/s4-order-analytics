-- Per order item: how much was delivered and billed, and when. Cancelled invoices don't count.
with items as (
    select * from {{ ref('stg_s4__sales_order_items') }}
),
deliveries as (
    select order_item_key,
           sum(delivered_qty)  as delivered_qty,
           min(goods_issue_on) as first_goods_issue_on,
           max(goods_issue_on) as last_goods_issue_on,
           count(*)            as delivery_count
    from {{ ref('stg_s4__deliveries') }}
    group by 1
),
billing as (
    select order_item_key,
           sum(net_amount) as billed_amount,
           min(billed_on)  as first_billed_on,
           max(billed_on)  as last_billed_on
    from {{ ref('stg_s4__billing_items') }}
    where not is_cancelled
    group by 1
)
select
    i.*,
    coalesce(d.delivered_qty, 0)              as delivered_qty,
    d.first_goods_issue_on,
    d.last_goods_issue_on,
    coalesce(d.delivery_count, 0)             as delivery_count,
    coalesce(b.billed_amount, 0)              as billed_amount,
    b.first_billed_on,
    b.last_billed_on,
    coalesce(d.delivered_qty, 0) >= i.ordered_qty                as is_fully_delivered,
    coalesce(b.billed_amount, 0) >= i.net_amount - 0.05          as is_fully_billed
from items i
left join deliveries d using (order_item_key)
left join billing b using (order_item_key)
