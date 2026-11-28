# Who can see what

Once customer, financial and people data live in one warehouse, access has to be designed, not left to whoever builds the next dashboard. This is the model the demo implements.

## Principle

Dashboards never query the warehouse. They connect to the semantic layer, and the semantic layer decides what each group sees. One place to define a metric, and the same place to define who may see it.

## Groups and data

| Data | Finance | Leadership | GTM (sales, marketing, CS) | Product | Regional sales |
|---|---|---|---|---|---|
| ARR, bridge, retention by segment or country | Yes | Yes | Yes | Yes | No |
| ARR per named customer | Yes | Yes | No | No | No |
| Pipeline, win rate, attribution | Yes | Yes | Yes | No | Own country only |
| Product usage | Yes | Yes | Yes | Yes | No |
| Invoices and outstanding amounts | Yes | No | No | No | No |
| HR data (salaries, reviews) | Not in the semantic layer at all | | | | |

Anyone outside these groups gets nothing: a view without a matching policy returns no rows.

## Where it is enforced

| Layer | Control |
|---|---|
| Warehouse | Raw and staging schemas are readable by the data team only. The semantic layer's service account reads the marts. Nobody else has a warehouse login |
| Semantic layer (Cube) | `access_policy` per view in `cube/model/views/views.yml`: which groups, which members, which rows |
| BI tool (Metabase) | One connection per group to Cube's SQL API. Metabase's own permissions decide who may use which connection |
| HR | A separate dataset with its own access, owned by the people team. It is never joined into the shared model; headcount totals can be published as an aggregate if finance needs them |

## Tested, not assumed

`verify_semantic_layer.py` asks the same questions as different groups and checks the answers against the warehouse: a GTM user gets no invoices and no customer names, a regional sales user gets only the own country, a wrong password and an unknown user are refused. The output of the last run is in `verification_output.txt`.

## What this demo leaves out

- Single sign-on: in production the groups come from the identity provider, not from a user name.
- Row-level rules per account owner (a sales rep sees only the own accounts) follow the same pattern as the country rule.
- Audit logging of who queried what.
