select
    invoices.invoice_id,
    invoices.account_id,
    cast(invoices.invoice_date as date) as invoice_date,
    lower(invoices.status) as status,
    invoices.currency,
    invoices.amount as amount_local,
    invoices.amount * fx.eur_per_unit as amount_eur
from {{ source('raw', 'billing_invoices') }} as invoices
left join {{ ref('plan_fx_rates') }} as fx
    on invoices.currency = fx.currency
