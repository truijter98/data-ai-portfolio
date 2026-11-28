select
    id as account_id,
    trim(account_name) as account_name,
    segment,
    billing_country as country,
    industry,
    cast(created_at as date) as created_on,
    upper(trim(account_name)) like 'TEST%' as is_test
from {{ source('raw', 'crm_accounts') }}
