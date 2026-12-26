# ERP migration and supply chain intelligence platform

A manufacturer is replacing its ERP. Its material, bill of materials and stock data is bad, so stock levels,
orders and prices are wrong. This project checks and migrates that data, builds a warehouse on it, exchanges EDI
documents, forecasts demand, reports, and governs the result.

It uses two public datasets that share no products and are never joined: Microsoft's AdventureWorks sample (the
manufacturer) and the M5 Walmart sales data (retail demand).

### ▶ [Open the live site](https://ritik7nehra.github.io/erp-supply-chain-intelligence/)

[Dashboard](https://ritik7nehra.github.io/erp-supply-chain-intelligence/dashboard/) · [Data quality lab](https://ritik7nehra.github.io/erp-supply-chain-intelligence/quality/) · [EDI lab](https://ritik7nehra.github.io/erp-supply-chain-intelligence/edi/) ·
[Demand and pricing](https://ritik7nehra.github.io/erp-supply-chain-intelligence/forecast/) · [Stock planner](https://ritik7nehra.github.io/erp-supply-chain-intelligence/stock/) · [Request sorter](https://ritik7nehra.github.io/erp-supply-chain-intelligence/sorter/) ·
[Project](https://ritik7nehra.github.io/erp-supply-chain-intelligence/project/)

**[Results](#results)** · **[See it](#see-it)** · **[Try it](#try-it)** · **[How it works](#how-it-works)** ·
**[Outputs](#open-the-outputs)** · **[Caveats](#read-before-quoting-a-number)**

[![Dashboard overview: revenue, margin, stock, forecast error and migration accuracy](docs/images/overview.png)](https://ritik7nehra.github.io/erp-supply-chain-intelligence/dashboard/)

## Results

<!-- results:start -->

|  | Goal | Target | Result |
|---|---|---|---|
| ✅ | Rows lost without a reason during migration | 0 | **0** |
| ✅ | Planted errors caught by the rules | at least 80% | **86.6%** |
| ✅ | Field accuracy of the last mock load | at least 99.9% | **99.9888%** |
| ✅ | Forecast error (WRMSSE, lower is better) | below 0.847 | **0.5926** |

**Click any line below to open it.**

<details>
<summary><b>Data migration</b>: 3 rehearsals took rejected rows from 824 to 0</summary>

| Mock | What changed | Loaded | Rejected | Open findings | Wrong fields | Field accuracy |
|---|---|---|---|---|---|---|
| 1 | Load the legacy extract as it is | 25,000 | 824 | 591 | 103 | 99.9527% |
| 2 | Add automated cleansing | 25,416 | 366 | 331 | 67 | 99.9696% |
| 3 | Add steward corrections and a cycle count | 25,773 | 0 | 175 | 25 | 99.9888% |

Control totals after the last mock: what the old system said, what was loaded, and the true figure.

| Control total | Old system | Loaded | True |
|---|---|---|---|
| Stock quantity | 484,230 | 336,251 | 336,251 |
| Stock value at standard cost | 35,809,989 | 20,650,171 | 20,650,171 |
| BOM component quantity | 5,598 | 5,550 | 5,400 |
| Open purchase order value | 3,917,793 | 3,939,534 | 3,939,534 |
| Open sales order value | 9,219 | 9,219 | 9,219 |

The data steward is simulated. [Full mock load log](docs/02_migration/mock_load_log.md)

</details>

<details>
<summary><b>Data quality</b>: 207 of 239 planted errors caught by 33 rules</summary>

| Area | Before | After | Records still failing |
|---|---|---|---|
| Bills of materials | 99.12% | 100.0% | 0 |
| Materials | 94.5% | 96.98% | 168 |
| Purchasing | 99.67% | 99.98% | 7 |
| Sales | 99.99% | 100.0% | 0 |
| Stock | 99.43% | 100.0% | 0 |
| Vendors | 95.45% | 100.0% | 0 |

Checked once, on current data: Customers 95.25%, Retail 100.0%, Vendors 100.0%.

False alarms: 0 (at most 2 across 20 random damage sets). Every miss is a kind of error designed to be hard or impossible to see. [Scorecard and inventory](docs/07_governance/data_inventory.md)

</details>

<details>
<summary><b>What bad data would have cost</b>: over-ordering fell from $408,581 to $2,289</summary>

| Data used | Items planned wrongly | Over-ordered | Under-ordered |
|---|---|---|---|
| Old ERP data | 69 | $408,581 | $204,402 |
| After migration | 45 | $2,289 | $47,337 |

6 months of demand for 180 products, against $12,770,162 planned from the true data. Items with no cost are not valued, so the money columns understate the error.

</details>

<details>
<summary><b>Demand forecast</b>: error 21% below the best simple method</summary>

| Method | WRMSSE | Shorter is better |
|---|---|---|
| **ensemble** | 0.593 | ██████████ |
| poisson_weighted | 0.625 | ███████████ |
| weekday average, 8 weeks | 0.753 | █████████████ |
| seasonal naive (last week) | 0.847 | ███████████████ |
| 28-day average | 0.946 | ████████████████ |
| naive (last day) | 1.752 | ██████████████████████████████ |

28 days ahead, item by store. The method was chosen on 4 earlier windows, but the holdout was looked at more than once. [Full results](docs/05_predict/results.md)

</details>

<details>
<summary><b>Price sensitivity</b>: usable by department, not by single item</summary>

| Department | Elasticity | 95% interval |
|---|---|---|
| FOODS_1 | -1.32 | -1.76 to -0.88 |
| FOODS_2 | -0.92 | -1.20 to -0.65 |
| FOODS_3 | -0.80 | -1.01 to -0.58 |
| HOBBIES_1 | -0.62 | -0.92 to -0.33 |
| HOBBIES_2 | -0.76 | -1.06 to -0.45 |
| HOUSEHOLD_1 | -0.38 | -0.67 to -0.09 |
| HOUSEHOLD_2 | -0.45 | -0.69 to -0.20 |

An elasticity of -1 means a 1% price rise sells 1% fewer units. These come from observed prices, not price experiments. Single items are not reliable: the two halves of history agree in sign 55.0% of the time.

</details>

<details>
<summary><b>Stock allocation</b>: the forecast helps, the optimiser adds almost nothing</summary>

| How stock is split across stores | Revenue | Units of sales lost | Of perfect foresight |
|---|---|---|---|
| equal split | $2,729,988 | 337,456 | 78.74% |
| by last 4 weeks' sales | $3,039,501 | 237,791 | 87.67% |
| by forecast | $3,076,388 | 223,884 | 88.73% |
| optimised | $3,076,966 | 224,001 | 88.75% |
| perfect foresight | $3,467,012 | 106,408 | 100.0% |

Supply equal to the forecast, scored against what actually sold.

</details>

<details>
<summary><b>EDI documents</b>: 1,425 written, 70 of 75 broken ones caught</summary>

| Set | Document | Written |
|---|---|---|
| 850 | Purchase order | 483 |
| 856 | Ship notice | 471 |
| 810 | Invoice | 471 |

Syntax errors in the generated documents: 0. Three-way match: 471 orders, 377 clean, 94 exceptions (44 billed for goods that failed inspection; 50 less shipped than ordered). [Documents](outputs/edi/)

</details>

<details>
<summary><b>Warehouse</b>: the largest table has 60 million rows</summary>

| Where | Result |
|---|---|
| DuckDB | 60 tables and views; largest `retail_marts.fct_daily_sales` with 60,034,810 rows |
| Last `dbt build` | 77 of 77 steps passed |
| Snowflake | 406 of 406 column checks on 17 mart tables matched DuckDB |


</details>

<details>
<summary><b>Request sorter</b>: right on 96.5% of the requests it answered</summary>

| Tested on 60 requests | Answered | Right |
|---|---|---|
| Rules and model together (the tool) | 95.0% | 96.5% |
| Rules only | 96.7% | 98.3% |
| Model only | 96.7% | 93.1% |

One author wrote the rules and the test sentences, so expect less on real requests. Rules alone scored higher than the combined tool on this test.

</details>

<details>
<summary><b>Plan and backlog</b>: 7 epics, 25 stories, 108 story points</summary>

[Requirements](docs/01_plan/requirements.md) · [Process flows](docs/01_plan/process_flows.md) · [Mapping](docs/01_plan/source_to_target_mapping.md) · [Rules](docs/01_plan/data_quality_rules.md) · [Backlog](docs/01_plan/jira_backlog.csv)

</details>

<!-- results:end -->

## See it

Open a line to see the screen.

<details>
<summary><b>Supply and inventory</b>: stock position, items to replenish, planning errors, EDI exceptions</summary>

![Supply and inventory page](docs/images/supply.png)

</details>

<details>
<summary><b>Demand and pricing</b>: forecast against actual, error by method and level</summary>

![Demand and pricing page](docs/images/demand.png)

</details>

<details>
<summary><b>Data migration</b>: three mock loads and control totals</summary>

![Data migration page](docs/images/migration.png)

</details>

<details>
<summary><b>Map</b>: customer cities and vendors</summary>

![Map page](docs/images/map.png)

</details>

<details>
<summary><b>Request sorter</b>: analytics, automation or AI?</summary>

[![Request sorter answering an example request](docs/images/sorter.png)](https://ritik7nehra.github.io/erp-supply-chain-intelligence/sorter/)

</details>

<details>
<summary><b>Power BI report</b>: the Executive page (all years together)</summary>

![Power BI Executive page](docs/images/powerbi_executive.png)

</details>

## Try it

**Nothing to install.** The [live site](https://ritik7nehra.github.io/erp-supply-chain-intelligence/) runs in your browser:

| Page | Then try |
|---|---|
| [Dashboard](https://ritik7nehra.github.io/erp-supply-chain-intelligence/dashboard/) | Switch tabs, filter the sales explorer and the map |
| [Data quality lab](https://ritik7nehra.github.io/erp-supply-chain-intelligence/quality/) | Play the three trial loads, then guess which planted errors get caught |
| [EDI lab](https://ritik7nehra.github.io/erp-supply-chain-intelligence/edi/) | Press **Break it** on an invoice and read what the checks say |
| [Demand and pricing](https://ritik7nehra.github.io/erp-supply-chain-intelligence/forecast/) | Pick a store and department; move the price slider |
| [Stock planner](https://ritik7nehra.github.io/erp-supply-chain-intelligence/stock/) | Split the stock across ten stores, then reveal what sold |
| [Request sorter](https://ritik7nehra.github.io/erp-supply-chain-intelligence/sorter/) | Type a request and see where it is routed |
| [Project](https://ritik7nehra.github.io/erp-supply-chain-intelligence/project/) | Browse the backlog, field mapping and data inventory |

To run it offline, press **Code**, then **Download ZIP**, and open `web/site/index.html`.
`python -m pipeline.live_site` rebuilds it from the pipeline's outputs.

<details>
<summary><b>Rebuild everything from the raw data</b> (about 15 minutes)</summary>

Needs macOS or Linux, [uv](https://docs.astral.sh/uv/), Node 20 or newer, about 3 GB of free disk and 8 GB of free memory.

```bash
make setup
```

```bash
make data
```

```bash
make all
```

`make airflow-test` runs the same steps through Airflow.

The repository does not hold the source data, the warehouse, the forecast file (`outputs/forecast/*.parquet`) or the
Power BI extracts (`dashboards/powerbi/data/`). `make data` downloads the sources and `make all` rebuilds the rest,
including the [results](#results) tables above.

Thread and memory use are capped (`SCIP_THREADS`, default 6; `SCIP_MEMORY_LIMIT`, default 8GB).

</details>

## How it works

```mermaid
flowchart LR
    AW["AdventureWorks<br/>manufacturer"] --> OLD["Old ERP copy<br/>with planted errors"]
    OLD --> MIG["Rules and<br/>3 mock loads"]
    MIG --> SAP["SAP-style tables"]
    SAP --> WH["Warehouse<br/>dbt on DuckDB and Snowflake"]
    OLD -- "order history" --> WH
    M5["M5 Walmart<br/>retail sales"] --> WH
    WH --> EDI["EDI<br/>850, 856, 810"]
    WH --> ML["Forecast, price,<br/>allocation"]
    WH --> BI["Dashboard and<br/>Power BI"]
    ML --> BI
    MIG --> GOV["Data inventory<br/>and scorecard"]
```

### The seven steps

| Step | Where | What is here | What is not |
|---|---|---|---|
| 1. Plan | [`docs/01_plan/`](docs/01_plan/) | Requirements, process flows, source-to-target mapping, rules, backlog CSV; the backlog is also in a Jira project | Jira was loaded after the work was done, not used to run it; nothing in Confluence |
| 2. Migrate | [`pipeline/`](pipeline/), [`outputs/`](outputs/) | Deliberate errors with a ledger, rules, 3 mock loads, reconciliation and cutover workbooks | SAP-*style* tables; nothing loaded into SAP |
| 3. Model | [`dbt/`](dbt/), [`orchestration/`](orchestration/) | DuckDB warehouse, dbt models and tests, Airflow DAGs; also built on Snowflake | Not run on BigQuery; Airflow does not schedule the Snowflake run |
| 4. Integrate | [`edi/`](edi/) | EDI 850, 856, 810 writer, parser, validator and three-way match in JavaScript | Not checked by a trading partner or a commercial validator |
| 5. Predict | [`pipeline/`](pipeline/) `forecast.py`, `elasticity.py`, `allocate.py`, `mrp.py` | Forecast, price sensitivity, stock allocation, material planning | No price experiments |
| 6. Report | [`dashboards/`](dashboards/), [`web/`](web/) | Self-contained dashboard with map and a multi-page site; CSV extracts, DAX and guides for Power BI and Looker Studio; a Power BI report was also built online | The Power BI report file is not here; no Looker Studio report was built |
| 7. Govern, apply AI | [`triage/`](triage/), [`docs/07_governance/`](docs/07_governance/) | Data inventory, quality scorecard, policy, request sorter, ServiceNow scripts | ServiceNow scripts never ran in ServiceNow |

## Snowflake

The same dbt project also builds on Snowflake. It has been run there: the dbt tests passed, and the column-by-column
comparison with the local warehouse matched in full ([`comparison.csv`](outputs/snowflake/comparison.csv)).

<details>
<summary><b>Run it on your own Snowflake account</b> (after <code>make all</code>)</summary>

```bash
make snowflake-deps
```

```bash
make snowflake-setup
```

```bash
make snowflake
```

The second command makes a key pair in `~/.snowflake/scip/` and writes SQL for you to run in Snowflake. That SQL
creates a service user limited to one database and one extra-small warehouse; no password is stored. The third uploads
about 7 million raw rows (personal data already masked), runs `dbt build`, and compares every mart with the local
one, writing `outputs/snowflake/comparison.csv`.

</details>

## Power BI

A five-page report (Executive, Supply, Retail, Map, Self-service) has been built from the extracts in the Power BI
service, in the browser. It sits in a private workspace, so it is not in this repository. The totals and main bar charts
were compared with the extracts and matched; the map's bubble sizes were not checked. The headline cards show all years
together, while the HTML dashboard's show twelve months, and `theme.json` has not been applied.

The [build guide](dashboards/powerbi/build_guide.md) lists the model and pages. It is written for Power BI Desktop; in
the service the tables were loaded from one Excel workbook instead of the CSV files.

## Open the outputs

| File | What it is |
|---|---|
| [`docs/results.md`](docs/results.md) | Objectives and one paragraph per step |
| [`reconciliation.xlsx`](outputs/reconciliation.xlsx) | Source-to-load reconciliation, with formulas |
| [`cutover_checklist.xlsx`](outputs/cutover_checklist.xlsx) | Go-live plan |
| [`load_files/mock3/`](outputs/load_files/mock3/) | SAP-style load files from the last rehearsal |
| [`edi/`](outputs/edi/) | Generated 850, 856 and 810 documents and the match exceptions |
| [`mock_load_log.md`](docs/02_migration/mock_load_log.md) | What each rehearsal rejected and why |
| [`05_predict/results.md`](docs/05_predict/results.md) | Forecast, price, allocation and planning results |
| [`data_inventory.md`](docs/07_governance/data_inventory.md) · [`governance_policy.md`](docs/07_governance/governance_policy.md) | Data owners, scorecard and policy |
| [`triage/servicenow/`](triage/servicenow/) | ServiceNow scripts, never run in ServiceNow |

## Read before quoting a number

> [!IMPORTANT]
> The errors this project catches were planted by the same author who wrote the rules that catch them.

**How the test data was made**

- AdventureWorks is fairly clean, so errors were added on purpose and logged. The same author wrote the errors
  and the rules that look for them.
- The data steward who fixes records is simulated by looking up the undamaged extract.
- A cycle count of the largest stock bins was added to the third mock load *after* the second showed badly
  inflated stock.

**Models**

- The forecast is scored with my own implementation of the M5 metric (WRMSSE). A test checks that it reproduces the
  organisers' published naive and seasonal naive scores at all 12 levels.
- The forecast ensemble was added after a holdout score had been seen. Selection used earlier windows only.
- Item-level price elasticities do not reproduce and should not be used. The department-level model was added
  after that was found.
- The stock optimiser is barely better than splitting in proportion to the forecast.
- The request sorter's test sentences, rules and training templates have one author.

**Sample data limits**

- Delivery performance cannot be analysed: in AdventureWorks every order ships the same number of days after it
  is placed, so everything looks on time.
- Many addresses have coordinates (0, 0). They are treated as unknown and left off the map.
- AdventureWorks has no base unit of measure per material; it is derived from BOM use.

**Sources**

- M5 was downloaded from [Nixtla's public copy](https://github.com/Nixtla/m5-forecasts), not from Kaggle. Check the
  competition's terms before using it beyond study.
- The map outlines are Natural Earth data (public domain), taken from the `naturalearth_lowres` files shipped
  inside the geopandas 0.14.4 package and converted once by `pipeline/worldmap.py`.
- `make data` checks both datasets against recorded SHA-256 hashes.

**Personal data**

HR, payment card, password, contact and document tables are not extracted. Individual customers' names appear
only in the legacy database and the ERP load files, never in the warehouse, dashboard or BI extracts; a test
checks this. The raw AdventureWorks download still contains the excluded tables.

[Back to top](#erp-migration-and-supply-chain-intelligence-platform)
