-- An invoice dated before its sales order was created means broken dates or a wrong reference.
select b.billing_document, b.billed_on, o.created_on
from {{ ref('stg_s4__billing_items') }} b
join {{ ref('stg_s4__sales_orders') }} o using (sales_order)
where b.billed_on < o.created_on
