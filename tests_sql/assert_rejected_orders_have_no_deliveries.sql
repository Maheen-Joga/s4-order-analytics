select o.sales_order
from {{ ref('fct_sales_orders') }} o
where o.is_rejected and o.delivered_on is not null
