# s4-order-analytics

Order-to-cash analytics for **SAP S/4HANA** data, built with **dbt** and **DuckDB**. Raw sales
orders, deliveries and invoices arrive in OData V2 shape. A dbt project deduplicates them, types
them, joins them into order and item facts, and reports the KPIs a sales operations team watches:
order value, on-time delivery, days from order to cash, and the unbilled backlog.
36 data tests guard every step.

![pipeline](https://github.com/Maheen-Joga/s4-order-analytics/actions/workflows/pipeline.yml/badge.svg)

`dbt` · `DuckDB` · `SQL` · `Python` · `SAP S/4HANA OData V2` · `data quality` · `GitHub Actions`

## The pipeline

```mermaid
flowchart LR
  subgraph extract [s4extract]
    S[SAP API sandbox<br/>API_SALES_ORDER_SRV] --> R
    G[seeded generator<br/>same fields and formats] --> R
  end
  R[(raw CSV<br/>all text)] --> STG[staging<br/>dedupe, type, /Date/ parsing]
  STG --> INT[int_order_item_fulfilment<br/>delivered and billed per item]
  INT --> F1[fct_order_items]
  F1 --> F2[fct_sales_orders]
  F2 --> K[o2c_monthly_kpis]
  F2 --> B[o2c_open_backlog]
  F2 --> D[dim_customers]
  FX[seed: fx_rates] --> F1
```

Every CI run generates the data, runs `dbt build`, and writes the
[KPI report](reports/o2c-report.md) into the run summary. A weekly scheduled run confirms the
pipeline still builds.

## What the models handle

The raw files look like what S/4HANA's APIs return, including the untidy parts (and a lopsided
customer base, where a few accounts bring most of the value):

| Problem in the raw data | Where it's handled |
|---|---|
| Delta loads deliver the same order twice, the older copy with a stale status | `stg_s4__sales_orders` keeps the latest `LastChangeDateTime` |
| Dates come as `/Date(1764547200000)/`, amounts as strings | `odata_ts` / `odata_date` macros, explicit decimal casts |
| An item ships in two partial deliveries | delivered quantity is summed per item, so an item counts as delivered only when the full quantity has shipped |
| An invoice is cancelled and issued again | cancelled billing items are excluded, so nothing is counted twice |
| USD and EUR orders | converted with the rate of the order's month (`seeds/fx_rates.csv`) |
| Rejected orders | counted as rejections, kept out of value and delivery KPIs |
| Header total disagrees with its items | reported as a **warning** by a data test, the marts use item amounts |

## KPIs

| KPI | Definition |
|---|---|
| On-time delivery | share of fully delivered orders whose **last** goods issue was on or before the requested delivery date |
| Order to cash | days from order creation to the last invoice, for fully billed orders |
| Unbilled backlog | ordered value not yet invoiced, by customer and age |

On the bundled dataset (1,235 raw order rows, 1,200 orders, Jan 2025 to Nov 2026), on-time delivery
is 70.0 % and order to cash averages 15.8 days. More than half of the late orders (192 of 338) had a
partial delivery, which is the kind of finding the item-level model exists to surface. Full numbers are in
[reports/o2c-report.md](reports/o2c-report.md).

## Data tests

- `unique` and `not_null` on every key, and `relationships` from items, deliveries and invoices back to their order
- `accepted_values` for status codes and currencies
- Singular tests: no invoice dated before its order, no delivery above the ordered quantity, no billing above the order value, no deliveries for rejected orders
- A warning-level test for header totals that differ from their items. The generator plants two, so the check is visibly working: `dbt build` ends with `PASS=47 WARN=1`

18 Python tests cover the OData reader (server paging through `__next`, `$skip` fallback, retries
that honour `Retry-After`, no retries on 401), the generator's referential integrity, and an
end-to-end run of `dbt build` on a fresh dataset. They also check that two extracts with
the same seed and different cut-offs agree on every document they share.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
export DBT_PROFILES_DIR=.

python -m s4extract synthetic          # writes data/raw/*.csv (--as-of 2026-06-01 for an earlier cut-off)
dbt build                              # 11 models, 36 data tests
python -m s4extract report             # KPI report as Markdown
pytest -q                              # 18 tests
```

### With the SAP API sandbox

```bash
export SAP_API_KEY=...                 # api.sap.com, Settings, Show API Key
python -m s4extract sandbox            # sales orders, items and business partners
dbt build
```

The sandbox extractor pulls sales orders, their items and business partners today. Deliveries and
billing documents are still written as empty files, so the warehouse builds and shows every
sandbox order as open. Pulling them from `API_OUTBOUND_DELIVERY_SRV` and
`API_BILLING_DOCUMENT_SRV` is the next step.

## About the data

The bundled dataset is **synthetic**. It's generated from seed 42 with the same field names, codes
and formats as the S/4HANA APIs, so the models run unchanged on a real extract. The FX rates in
`seeds/fx_rates.csv` are illustrative, not ECB reference rates.

## Layout

```
s4extract/        OData V2 reader, sandbox extractor, seeded generator, report
models/staging/   one model per source, typed and deduplicated
models/intermediate/  item-level fulfilment
models/marts/     facts, customer dimension, KPI and backlog marts
tests_sql/        singular data tests
seeds/            FX rates
tests/            pytest: reader, generator, end-to-end dbt run
```

## License

MIT
