-- Billing more than the order value (beyond rounding on split deliveries) points to double billing.
select order_item_key, net_amount, billed_amount
from {{ ref('int_order_item_fulfilment') }}
where billed_amount > net_amount + 0.05
