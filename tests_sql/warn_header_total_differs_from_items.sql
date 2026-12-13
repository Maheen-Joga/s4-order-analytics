{{ config(severity = 'warn') }}
-- Header TotalNetAmount should equal the sum of item NetAmount. A difference is reported, not fatal:
-- the marts use item amounts, and the finding goes to whoever owns the source data.
select sales_order, header_net_amount, net_amount, header_net_amount - net_amount as difference
from {{ ref('fct_sales_orders') }}
where abs(header_net_amount - net_amount) > 0.01
