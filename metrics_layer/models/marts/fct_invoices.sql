select
    invoices.invoice_id,
    invoices.account_id,
    invoices.invoice_date,
    invoices.status,
    invoices.amount_eur,
    invoices.status = 'open' as is_outstanding
from {{ ref('stg_billing__invoices') }} as invoices
inner join {{ ref('dim_account') }} as accounts
    on accounts.account_id = invoices.account_id
