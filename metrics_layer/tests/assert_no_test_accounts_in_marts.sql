select arr.account_id
from {{ ref('fct_arr_monthly') }} as arr
inner join {{ ref('stg_crm__accounts') }} as accounts
    on accounts.account_id = arr.account_id
where accounts.is_test
