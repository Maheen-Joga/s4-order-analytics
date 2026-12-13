select
    DeliveryDocument                                       as delivery,
    cast(DeliveryDocumentItem as integer)                  as delivery_item,
    ReferenceSDDocument || '-' || ReferenceSDDocumentItem  as order_item_key,
    ReferenceSDDocument                                    as sales_order,
    cast(ActualDeliveryQuantity as decimal(13, 3))         as delivered_qty,
    {{ odata_date('ActualGoodsMovementDate') }}            as goods_issue_on
from {{ source('s4_raw', 'deliveries') }}
