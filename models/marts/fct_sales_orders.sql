with items as (
    select * from {{ ref('fct_order_items') }}
),
orders as (
    select * from {{ ref('stg_s4__sales_orders') }}
)
select
    o.sales_order,
    o.customer_id,
    o.sales_org,
    o.created_on,
    date_trunc('month', o.created_on)::date          as order_month,
    o.requested_delivery_on,
    o.currency,
    o.process_status,
    o.is_rejected,
    o.header_net_amount,
    count(*)                                         as item_count,
    sum(i.net_amount)                                as net_amount,
    sum(i.net_amount_eur)                            as net_amount_eur,
    sum(i.billed_amount_eur)                         as billed_amount_eur,
    bool_and(i.is_fully_delivered)                   as is_fully_delivered,
    bool_and(i.is_fully_billed)                      as is_fully_billed,
    bool_and(i.is_on_time)                           as is_on_time,
    max(i.last_goods_issue_on)                       as delivered_on,
    max(i.last_billed_on)                            as billed_on,
    case when bool_and(i.is_fully_billed) then max(i.last_billed_on) - any_value(o.created_on) end as order_to_cash_days
from orders o
join items i using (sales_order)
group by o.sales_order, o.customer_id, o.sales_org, o.created_on, o.requested_delivery_on,
         o.currency, o.process_status, o.is_rejected, o.header_net_amount
