# 9 · Customer analytics: segments, churn and cost-to-serve per store

**Business question:** which stores are alike, which are about to leave, what is each customer really worth, and what should each store be selling that it isn't?

Data: 180 fictional customers (drugstores, pharmacies, hospitals), 30,000 orders and 220,000 order lines over two years. The generator hides one real-world mechanism on purpose: poor delivery performance makes customers leave. The analysis has to find it, and does.

**Start with the notebook:** [Machine learning per drugstore](../notebooks/01_customer_segments_and_churn.ipynb)

## What it does

| Analysis | Method | Result |
|---|---|---|
| Store segments | K-means on category mix and ordering behaviour, k chosen by silhouette score | 3 segments: health & OTC, seasonal & wellness, beauty & derma |
| Churn prediction | Logistic regression vs. gradient boosting, 20 snapshots, CV grouped by customer | ROC AUC 0.71 vs. 0.59 for the naive rule; the 10% highest scores contain 32% of the churners (3.2× lift) |
| Churn drivers | Standardised coefficients | A region with weak delivery (OTIF 78%), falling order frequency and recent delivery failures |
| Call list | Churn probability × last-12-month net margin | Customers ranked by expected loss |
| Cost-to-serve | Net margin after delivery, handling and rush-order costs | 22 of 168 customers lose money; top 20% earn 84% of net margin |
| Assortment gaps | Products that ≥ 50% of segment peers buy and the store doesn't | A concrete list per store, scaled to store size |
| Basket analysis | Support, confidence and lift on order lines | Products that are ordered together |

![Churn by region](../docs/img/customer_churn_region.png)

![Churn drivers](../docs/img/churn_drivers.png)

![Store segments](../docs/img/store_segments.png)

![Value at risk](../docs/img/value_at_risk.png)

![Whale curve](../docs/img/whale_curve.png)

## What I would tell management

1. **Churn here is a service problem, not a price problem.** One region delivers 78% on time and in full and loses 59% of its customers. Fix the route before offering discounts.
2. **Call the ten customers on the list this week.** The list weighs risk against margin: a hospital at 4% risk can matter more than a small store at 15%.
3. **Stop treating all customers the same.** A small group costs more to serve than it earns: introduce a minimum order value or fewer delivery days for them.
4. **Give account managers the assortment gaps per store.** It turns a courtesy visit into a sales conversation.

## Design choices

- **Grouped cross-validation.** Snapshots of the same customer never appear in both train and test, otherwise the score flatters the model.
- **A naive baseline.** "Days since last order" is what a sales team already uses; the model has to beat it.
- **The simpler model wins.** With under 3% positives, logistic regression ranks better than gradient boosting (AUC 0.71 vs. 0.67), its predicted churn rate is close to the actual one (3.6% vs. 2.8%), and its drivers can be explained to a sales manager.
- **Honest limits.** AUC 0.71 is useful for ranking a call list, not for automated decisions. Assortment revenue is an upper bound.

## Run

```bash
python -m customer_analytics.run     # report and CSVs in customer_analytics/output/
```
