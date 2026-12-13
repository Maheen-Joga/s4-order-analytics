-- What's ordered but not yet billed, by customer and age at the data cut-off.
with cutoff as (
    select max(created_on) as as_of from {{ ref('fct_sales_orders') }}
)
select
    o.customer_id,
    c.customer_name,
    case
        when cutoff.as_of - o.created_on <= 7  then '0-7 days'
        when cutoff.as_of - o.created_on <= 30 then '8-30 days'
        else 'over 30 days'
    end                                                  as age_bucket,
    count(*)                                             as open_orders,
    round(sum(o.net_amount_eur - o.billed_amount_eur), 2) as unbilled_eur
from {{ ref('fct_sales_orders') }} o
cross join cutoff
left join {{ ref('dim_customers') }} c using (customer_id)
where not o.is_rejected and not o.is_fully_billed
group by all
order by unbilled_eur desc
