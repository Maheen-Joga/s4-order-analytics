select
    BillingDocument                                   as billing_document,
    cast(BillingDocumentItem as integer)              as billing_item,
    SalesDocument || '-' || SalesDocumentItem         as order_item_key,
    SalesDocument                                     as sales_order,
    {{ odata_date('BillingDocumentDate') }}           as billed_on,
    cast(NetAmount as decimal(15, 2))                 as net_amount,
    TransactionCurrency                               as currency,
    lower(BillingDocumentIsCancelled) = 'true'        as is_cancelled
from {{ source('s4_raw', 'billing_items') }}
