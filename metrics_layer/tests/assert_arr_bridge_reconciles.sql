select
    month,
    sum(prior_arr) as opening_arr,
    sum(new_arr + expansion_arr - contraction_arr - churned_arr) as movements,
    sum(arr) as closing_arr
from {{ ref('fct_arr_monthly') }}
group by 1
having abs(sum(prior_arr) + sum(new_arr + expansion_arr - contraction_arr - churned_arr) - sum(arr)) > 0.01
