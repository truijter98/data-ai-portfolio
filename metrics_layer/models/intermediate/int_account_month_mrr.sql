with months as (

    select
        month_start,
        {{ dbt.last_day('month_start', 'month') }} as month_end
    from {{ ref('months') }}

),

subscriptions as (

    select * from {{ ref('stg_billing__subscriptions') }}

)

select
    subscriptions.account_id,
    months.month_start as month,
    sum(subscriptions.mrr_eur) as mrr_eur
from months
inner join subscriptions
    on subscriptions.started_on <= months.month_end
    and (subscriptions.ended_on is null or subscriptions.ended_on >= months.month_end)
group by 1, 2
