# Metric dictionary

Generated from the Cube data model (`python -m metrics_layer.build_dictionary`). Do not edit by hand: change the definition in `cube/model/`, and this page and every dashboard change with it.

## revenue

ARR, the monthly ARR bridge and retention. The one place every team gets its revenue numbers from.

| Metric | Definition | Owner |
|---|---|---|
| `revenue.arr` | Annual recurring revenue: monthly recurring revenue of subscriptions active on the last day of the month, times 12, in EUR at the fixed plan FX rates. Adds up across customers, not across months: always split by month, or use current_arr. | Finance |
| `revenue.current_arr` | ARR in the latest closed month. | Finance |
| `revenue.opening_arr` | ARR at the end of the previous month. | Finance |
| `revenue.new_arr` | ARR from customers in their first paid month, or returning after having churned. | Finance |
| `revenue.expansion_arr` | Increase in ARR from customers who already paid last month. | Finance |
| `revenue.contraction_arr` | Decrease in ARR from customers who still pay. | Finance |
| `revenue.churned_arr` | ARR lost from customers who paid last month and pay nothing this month. | Finance |
| `revenue.net_new_arr` | New plus expansion, minus contraction and churn. Equals closing ARR minus opening ARR. | Finance |
| `revenue.customers` | Customers with ARR above zero in the month. | Finance |
| `revenue.net_revenue_retention` | Today's ARR from the customers we had 12 months ago, divided by their ARR 12 months ago. Includes expansion, contraction and churn; excludes customers won since. | Finance |
| `revenue.gross_revenue_retention` | Like net revenue retention, but expansion is not counted, so it can never exceed 100%. | Finance |

Can be split by: `month`, `movement_type`, `account_name`, `segment`, `country`, `industry`, `acquisition_channel`.

Who can see it:

- **finance, leadership**: everything
- **gtm, product**: everything except account_name
- Everyone else: no access

## sales_pipeline

Opportunities, win rate and marketing attribution.

| Metric | Definition | Owner |
|---|---|---|
| `sales_pipeline.opportunities` | – | Revenue operations |
| `sales_pipeline.pipeline_created` | Annual value of opportunities by creation date, in EUR at plan FX rates. | Revenue operations |
| `sales_pipeline.won_arr` | Annual value of won opportunities. | Revenue operations |
| `sales_pipeline.won_opportunities` | – | Revenue operations |
| `sales_pipeline.closed_opportunities` | – | Revenue operations |
| `sales_pipeline.win_rate` | Won opportunities divided by closed (won plus lost) opportunities. Open opportunities are left out. | Revenue operations |
| `sales_pipeline.avg_sales_cycle_days` | Average days from creation to close, for won opportunities. | Revenue operations |

Can be split by: `opportunity_type`, `stage`, `first_touch_channel`, `last_touch_channel`, `created_on`, `closed_on`, `segment`, `country`, `industry`.

Who can see it:

- **finance, leadership, gtm**: everything
- **regional_sales**: everything; only rows where country equals the user's own country
- Everyone else: no access

## product_usage

Interviews and active accounts.

| Metric | Definition | Owner |
|---|---|---|
| `product_usage.interviews` | Interviews completed on the platform. | Product |
| `product_usage.active_seats` | – | Product |
| `product_usage.active_accounts` | Accounts with at least one completed interview in the period. | Product |
| `product_usage.interviews_per_active_account` | – | Product |

Can be split by: `month`, `segment`, `country`.

Who can see it:

- **product, gtm, leadership, finance**: everything
- Everyone else: no access

## receivables

Invoiced and outstanding amounts. Finance only.

| Metric | Definition | Owner |
|---|---|---|
| `receivables.invoiced` | – | Finance |
| `receivables.outstanding` | Invoiced amount that has not been paid yet. | Finance |

Can be split by: `status`, `invoice_date`, `account_name`, `segment`, `country`.

Who can see it:

- **finance**: everything
- Everyone else: no access
