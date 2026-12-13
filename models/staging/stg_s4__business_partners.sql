select
    BusinessPartner          as customer_id,
    BusinessPartnerFullName  as customer_name,
    Country                  as country
from {{ source('s4_raw', 'business_partners') }}
