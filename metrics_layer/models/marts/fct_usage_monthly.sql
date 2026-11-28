select
    {{ dbt.concat(["usage.account_id", "'-'", "cast(usage.month as " ~ dbt.type_string() ~ ")"]) }} as account_month_key,
    usage.account_id,
    usage.month,
    usage.interviews_completed,
    usage.active_seats
from {{ ref('stg_product__usage_monthly') }} as usage
inner join {{ ref('dim_account') }} as accounts
    on accounts.account_id = usage.account_id
