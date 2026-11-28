with opportunities as (

    select * from {{ ref('stg_crm__opportunities') }}

),

touches as (

    select * from {{ ref('stg_marketing__touches') }}

),

ranked as (

    select
        opportunities.opportunity_id,
        touches.channel,
        row_number() over (partition by opportunities.opportunity_id order by touches.touched_at) as first_rank,
        row_number() over (partition by opportunities.opportunity_id order by touches.touched_at desc) as last_rank
    from opportunities
    inner join touches
        on touches.account_id = opportunities.account_id
        and cast(touches.touched_at as date) <= opportunities.created_on

)

select
    opportunity_id,
    max(case when first_rank = 1 then channel end) as first_touch_channel,
    max(case when last_rank = 1 then channel end) as last_touch_channel,
    count(*) as touches_before_opportunity
from ranked
group by 1
