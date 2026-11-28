with accounts as (

    select * from {{ ref('stg_crm__accounts') }}
    where not is_test

),

first_touch as (

    select account_id, channel
    from (
        select
            account_id,
            channel,
            row_number() over (partition by account_id order by touched_at) as touch_rank
        from {{ ref('stg_marketing__touches') }}
    ) as ranked
    where touch_rank = 1

),

paid as (

    select
        account_id,
        min(month) as first_paid_month,
        max(month) as last_paid_month
    from {{ ref('int_account_month_mrr') }}
    group by 1

),

latest as (

    select account_id, mrr_eur * 12 as current_arr
    from {{ ref('int_account_month_mrr') }}
    where month = (select max(month_start) from {{ ref('months') }})

)

select
    accounts.account_id,
    accounts.account_name,
    accounts.segment,
    accounts.country,
    accounts.industry,
    accounts.created_on,
    first_touch.channel as first_touch_channel,
    paid.first_paid_month,
    paid.last_paid_month,
    coalesce(latest.current_arr, 0) as current_arr,
    latest.account_id is not null as is_active_customer
from accounts
left join first_touch on first_touch.account_id = accounts.account_id
left join paid on paid.account_id = accounts.account_id
left join latest on latest.account_id = accounts.account_id
