-- One row per sales order. Delta extracts can deliver an order twice, so keep the latest change.
with typed as (
    select
        SalesOrder                                    as sales_order,
        SalesOrderType                                as order_type,
        SalesOrganization                             as sales_org,
        SoldToParty                                   as customer_id,
        {{ odata_date('CreationDate') }}              as created_on,
        {{ odata_ts('LastChangeDateTime') }}          as last_changed_at,
        {{ odata_date('RequestedDeliveryDate') }}     as requested_delivery_on,
        cast(TotalNetAmount as decimal(15, 2))        as header_net_amount,
        TransactionCurrency                           as currency,
        OverallSDProcessStatus                        as process_status,
        coalesce(OverallSDDocumentRejectionSts, '') = 'C' as is_rejected
    from {{ source('s4_raw', 'sales_orders') }}
)
select * exclude (rn)
from (
    select *, row_number() over (partition by sales_order order by last_changed_at desc) as rn
    from typed
)
where rn = 1
