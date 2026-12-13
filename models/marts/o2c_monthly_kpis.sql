-- Order-to-cash KPIs by the month an order was created. Rejected orders only count as rejections.
select
    order_month,
    count(*) filter (where not is_rejected)                                    as orders,
    count(*) filter (where is_rejected)                                        as rejected_orders,
    round(100.0 * count(*) filter (where is_rejected) / count(*), 1)           as rejection_rate_pct,
    round(sum(net_amount_eur) filter (where not is_rejected), 2)               as order_value_eur,
    round(sum(billed_amount_eur) filter (where not is_rejected), 2)            as billed_value_eur,
    round(100.0 * count(*) filter (where is_on_time and not is_rejected)
          / nullif(count(*) filter (where is_fully_delivered and not is_rejected), 0), 1) as on_time_delivery_pct,
    round(avg(order_to_cash_days) filter (where not is_rejected), 1)           as avg_order_to_cash_days,
    round(median(order_to_cash_days) filter (where not is_rejected), 1)        as median_order_to_cash_days,
    count(*) filter (where not is_rejected and not is_fully_billed)            as open_orders
from {{ ref('fct_sales_orders') }}
group by 1
order by 1
