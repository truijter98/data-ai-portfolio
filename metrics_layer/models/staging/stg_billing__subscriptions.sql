select
    subscriptions.subscription_id,
    subscriptions.account_id,
    cast(subscriptions.started_on as date) as started_on,
    cast(subscriptions.ended_on as date) as ended_on,
    subscriptions.currency,
    subscriptions.mrr as mrr_local,
    subscriptions.mrr * fx.eur_per_unit as mrr_eur
from {{ source('raw', 'billing_subscriptions') }} as subscriptions
left join {{ ref('plan_fx_rates') }} as fx
    on subscriptions.currency = fx.currency
