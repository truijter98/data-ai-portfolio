with ranked as (

    select
        *,
        row_number() over (partition by opportunity_id order by _loaded_at desc) as recency
    from {{ source('raw', 'crm_opportunities') }}

)

select
    opportunity_id,
    account_id,
    lower(type) as opportunity_type,
    lower(stage) as stage,
    cast(created_at as date) as created_on,
    cast(closed_at as date) as closed_on,
    amount as amount_local,
    currency
from ranked
where recency = 1
