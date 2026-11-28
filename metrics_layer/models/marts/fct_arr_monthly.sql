with months as (

    select month_start as month from {{ ref('months') }}

),

customers as (

    select account_id, first_paid_month
    from {{ ref('dim_account') }}
    where first_paid_month is not null

),

grid as (

    select customers.account_id, customers.first_paid_month, months.month
    from customers
    inner join months on months.month >= customers.first_paid_month

),

arr as (

    select
        grid.account_id,
        grid.month,
        grid.first_paid_month,
        coalesce(mrr.mrr_eur, 0) * 12 as arr
    from grid
    left join {{ ref('int_account_month_mrr') }} as mrr
        on mrr.account_id = grid.account_id
        and mrr.month = grid.month

),

compared as (

    select
        *,
        coalesce(lag(arr) over (partition by account_id order by month), 0) as prior_arr,
        coalesce(lag(arr, 12) over (partition by account_id order by month), 0) as arr_12m_ago
    from arr

)

select
    {{ dbt.concat(["account_id", "'-'", "cast(month as " ~ dbt.type_string() ~ ")"]) }} as account_month_key,
    account_id,
    month,
    arr,
    prior_arr,
    arr_12m_ago,
    arr - prior_arr as net_new_arr,
    case
        when prior_arr = 0 and arr > 0 and month = first_paid_month then 'new'
        when prior_arr = 0 and arr > 0 then 'reactivation'
        when prior_arr > 0 and arr = 0 then 'churn'
        when arr > prior_arr then 'expansion'
        when arr < prior_arr then 'contraction'
        when arr > 0 then 'retained'
        else 'inactive'
    end as movement_type,
    case when prior_arr = 0 and arr > 0 then arr else 0 end as new_arr,
    case when prior_arr > 0 and arr > prior_arr then arr - prior_arr else 0 end as expansion_arr,
    case when arr > 0 and arr < prior_arr then prior_arr - arr else 0 end as contraction_arr,
    case when prior_arr > 0 and arr = 0 then prior_arr else 0 end as churned_arr,
    case when arr_12m_ago > 0 then arr else 0 end as arr_from_customers_12m_ago,
    case when arr_12m_ago > 0 then least(arr, arr_12m_ago) else 0 end as retained_arr_12m,
    month = (select max(month) from months) as is_latest_month
from compared
