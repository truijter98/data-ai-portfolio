with billing as (

    select
        months.month_start as month,
        sum(subscriptions.mrr_eur) * 12 as arr
    from {{ ref('months') }} as months
    inner join {{ ref('stg_billing__subscriptions') }} as subscriptions
        on subscriptions.started_on <= {{ dbt.last_day('months.month_start', 'month') }}
        and (subscriptions.ended_on is null or subscriptions.ended_on >= {{ dbt.last_day('months.month_start', 'month') }})
    inner join {{ ref('stg_crm__accounts') }} as accounts
        on accounts.account_id = subscriptions.account_id
        and not accounts.is_test
    group by 1

),

mart as (

    select month, sum(arr) as arr
    from {{ ref('fct_arr_monthly') }}
    group by 1

)

select billing.month, billing.arr as billing_arr, mart.arr as mart_arr
from billing
left join mart on mart.month = billing.month
where abs(billing.arr - coalesce(mart.arr, 0)) > 0.01
