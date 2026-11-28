select
    account_id,
    cast(month as date) as month,
    interviews_completed,
    active_seats
from {{ source('raw', 'product_usage_monthly') }}
