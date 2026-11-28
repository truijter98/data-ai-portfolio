with opportunities as (

    select * from {{ ref('stg_crm__opportunities') }}

),

accounts as (

    select account_id, segment, country from {{ ref('dim_account') }}

),

touches as (

    select * from {{ ref('int_opportunity_touches') }}

),

fx as (

    select * from {{ ref('plan_fx_rates') }}

)

select
    opportunities.opportunity_id,
    opportunities.account_id,
    accounts.segment,
    accounts.country,
    opportunities.opportunity_type,
    opportunities.stage,
    opportunities.created_on,
    opportunities.closed_on,
    opportunities.amount_local * fx.eur_per_unit as amount_eur,
    case
        when opportunities.opportunity_type = 'expansion' then 'Customer success'
        else coalesce(touches.first_touch_channel, 'Unknown')
    end as first_touch_channel,
    case
        when opportunities.opportunity_type = 'expansion' then 'Customer success'
        else coalesce(touches.last_touch_channel, 'Unknown')
    end as last_touch_channel,
    opportunities.stage = 'won' as is_won,
    opportunities.stage in ('won', 'lost') as is_closed,
    case
        when opportunities.closed_on is not null
            then {{ dbt.datediff('opportunities.created_on', 'opportunities.closed_on', 'day') }}
    end as sales_cycle_days
from opportunities
inner join accounts on accounts.account_id = opportunities.account_id
left join touches on touches.opportunity_id = opportunities.opportunity_id
left join fx on fx.currency = opportunities.currency
