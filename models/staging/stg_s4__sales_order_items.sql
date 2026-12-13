select
    SalesOrder                                   as sales_order,
    cast(SalesOrderItem as integer)              as item,
    SalesOrder || '-' || SalesOrderItem          as order_item_key,
    Material                                     as material,
    cast(RequestedQuantity as decimal(13, 3))    as ordered_qty,
    RequestedQuantityUnit                        as unit,
    cast(NetAmount as decimal(15, 2))            as net_amount,
    TransactionCurrency                          as currency
from {{ source('s4_raw', 'sales_order_items') }}
