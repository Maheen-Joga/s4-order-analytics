select
    c.customer_id,
    c.customer_name,
    c.country,
    min(o.created_on)                                       as first_order_on,
    max(o.created_on)                                       as last_order_on,
    count(o.sales_order) filter (where not o.is_rejected)   as orders,
    coalesce(sum(o.net_amount_eur) filter (where not o.is_rejected), 0) as lifetime_value_eur
from {{ ref('stg_s4__business_partners') }} c
left join {{ ref('fct_sales_orders') }} o using (customer_id)
group by all
