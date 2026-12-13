-- Over-delivery isn't allowed for these item categories.
select order_item_key, ordered_qty, delivered_qty
from {{ ref('int_order_item_fulfilment') }}
where delivered_qty > ordered_qty
