# Store insights — operating model

How the product runs once it is live: the three workflows, who does what, and the agreements with the stores. Written for a wholesaler that serves independent and franchise stores, starting with a small pilot.

## 1. Workflows

### A. Connecting a store (once per store)

| Step | What happens | Why |
|---|---|---|
| 1. Data agreement | The owner, or the franchise organisation, signs for the use of till data | Nothing is loaded before this exists |
| 2. Till connection | One standard connection per POS system (API or a daily file), no custom work per store | Keeps the cost per store low |
| 3. Load history | At least 24 months of sales | Every season is in the data twice |
| 4. Match master data | Store articles are matched to the wholesaler's article file by EAN; the rest goes to a reject list | Unmatched articles are visible, not lost |
| 5. Check quality | Monthly revenue totals are compared with the owner's own figures | The owner must recognise the numbers |
| 6. Give access | An account linked to exactly one store and to the layers that store uses | Access is decided here, not in the report |
| 7. Explain | An account manager walks through the first report with the owner | A report nobody understands is not used |

### B. Daily data run (automatic, at night)

1. Fetch yesterday's till exports and the wholesaler's own deliveries.
2. Store them unchanged (bronze), so everything can be rebuilt.
3. Check: is every store in, do totals reconcile, are there unknown articles? A missing store raises an alert.
4. Clean and match (silver): remove duplicates, net returns, link articles and stores.
5. Fill the reporting model (gold): facts for sales, deliveries and stock; dimensions for store, article, date and promotion.
6. Calculate the figures for layer 1.

### C. Model cycle

| When | What |
|---|---|
| Every two weeks | Forecast per store and category; order advice from forecast, stock and delivery time; report issued |
| Every two weeks | Forecast compared with actual sales, per store and category |
| Monthly | Models refitted. A store whose model scores worse than "same week last year" falls back to that rule automatically |
| Once a year | Year overview per store |
| During the pilot | A category specialist reviews the advice before it goes out; later only samples |

## 2. Roles

A pilot with layer 1 can be run by one broad person, provided four things come from the existing organisation.

| Role | Responsibility | Pilot | At scale |
|---|---|---|---|
| Analytics engineer | Connections, data model, reports, access per store, data quality | The one dedicated person | Stays the owner of the platform |
| Product owner (commercial) | Which stores, which questions, what the report should change in behaviour | Part-time, from sales or category management | Part-time |
| Category specialist | Reviews forecasts and advice; knows promotions and launches | A few hours per cycle | Samples only |
| Account manager | Onboarding and the conversation with the owner | Existing role | Existing role |
| IT / security | Environment, identities, backups | On request | On request |
| Privacy officer | Data agreement, retention, questions from stores | Review at the start | Yearly review |
| Data scientist | Forecast models and their monitoring | Not needed for layer 1 | From layer 2 onwards |

## 3. Data agreement: the terms that matter

| Topic | Agreement |
|---|---|
| Purpose | Till data is used to make this store's report and to improve the forecasts. Not for pricing decisions about the store |
| What is shared | Sales and stock per article per day. No receipts, no customer data, no staff data |
| Who sees what | The owner sees the own store. Account managers see their own stores. Other stores are only ever shown as a group of at least five |
| Pooled learning | Seasonal patterns are learned from all participating stores together. This is stated explicitly, because it is the one place where data is combined |
| Language model | Receives only the calculated figures of the one store, never raw data. Its text is marked and checked |
| Retention | Raw exports are kept for a fixed period and then deleted; aggregated figures are kept longer |
| Exit | When a store stops, its data is removed from the reports and from the next model refit |

## 4. Decisions taken, and why

| Decision | Reason |
|---|---|
| Start with layer 1 only | A forecast on data nobody has checked destroys trust in the whole product |
| Pilot stores that buy mostly through the wholesaler | Otherwise the purchase picture is incomplete and the advice is wrong |
| A simple model per store with a shared seasonal profile | As accurate as a pooled machine learning model in the test, explainable, and works for a new store after eight weeks |
| Slow movers get a fixed rule, not a model | Fewer than three units a week is noise; a model adds nothing |
| The order advice is rules, not AI | The owner must be able to check why a number is what it is |
| Price and promotion advice come last | The hardest advice, needs promotion history and alignment with the franchise |
| The report is issued every two weeks | Matches the order horizon; a daily report would not be read |
