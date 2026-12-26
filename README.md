# ERP migration and supply chain intelligence platform

[![CI](https://github.com/Ritik7nehra/erp-supply-chain-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/Ritik7nehra/erp-supply-chain-intelligence/actions/workflows/ci.yml)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![SQL](https://img.shields.io/badge/SQL-DuckDB-FFF000?logo=duckdb&logoColor=black)
![dbt](https://img.shields.io/badge/dbt-FF694B?logo=dbt&logoColor=white)
![Snowflake](https://img.shields.io/badge/Snowflake-29B5E8?logo=snowflake&logoColor=white)
![Airflow](https://img.shields.io/badge/Apache%20Airflow-017CEE?logo=apacheairflow&logoColor=white)
![Power BI](https://img.shields.io/badge/Power%20BI-F2C811)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?logo=scikitlearn&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?logo=javascript&logoColor=black)
![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)

A manufacturer is replacing its ERP, and its material, bill of materials and stock data is bad. This project checks
and migrates that data, builds a tested warehouse on it, and shows in reports what the bad data would have cost.

### ▶ [Open the live site](https://ritik7nehra.github.io/erp-supply-chain-intelligence/)

[Dashboard](https://ritik7nehra.github.io/erp-supply-chain-intelligence/dashboard/) · [Data quality lab](https://ritik7nehra.github.io/erp-supply-chain-intelligence/quality/) · [EDI lab](https://ritik7nehra.github.io/erp-supply-chain-intelligence/edi/) ·
[Demand and pricing](https://ritik7nehra.github.io/erp-supply-chain-intelligence/forecast/) · [Stock planner](https://ritik7nehra.github.io/erp-supply-chain-intelligence/stock/) · [Request sorter](https://ritik7nehra.github.io/erp-supply-chain-intelligence/sorter/) ·
[Project](https://ritik7nehra.github.io/erp-supply-chain-intelligence/project/)

<!-- headline:start -->

| Question | Answer |
|---|---|
| What would the bad data have cost? | In a planning simulation, **$408,581** of over-ordering on the old data, $2,289 after migration |
| Can the migration be trusted? | **0 rows** lost without a reason; 99.9888% of fields right; 207 of 239 planted errors caught |
| Can demand be forecast? | Error **21% lower** than the best simple method, on 28 days the model never saw (retail data) |
| Where is money being lost? | Sales through resellers make **-1.8% margin**, against 41.4% online, over twelve months |
| What did the data rules miss? | "Extra zero" part counts. A SQL check finds **214 of 220** of them on 30 new sets of random errors, and flags no undamaged lines |

<!-- headline:end -->

All of it runs on public sample data. The errors were planted on purpose and the data steward is simulated; see
[before quoting a number](#read-before-quoting-a-number).

**[Screens](#screens)** · **[Skills](#skills-and-technology)** · **[SQL findings](#what-the-sql-analysis-found)** ·
**[How it works](#how-it-works)** · **[Check it yourself](#check-it-yourself)** · **[All results](#results)** ·
**[Outputs](#open-the-outputs)**

## Screens

[![Dashboard overview: revenue, margin, stock, forecast error and migration accuracy](docs/images/overview.png)](https://ritik7nehra.github.io/erp-supply-chain-intelligence/dashboard/)

<table>
<tr>
<td width="50%" valign="top">
<a href="https://ritik7nehra.github.io/erp-supply-chain-intelligence/dashboard/"><img src="docs/images/supply.png" alt="Supply and inventory page"></a>
<br><b>Supply and inventory</b>: stock position, items to replenish, planning errors, EDI exceptions
</td>
<td width="50%" valign="top">
<a href="https://ritik7nehra.github.io/erp-supply-chain-intelligence/dashboard/"><img src="docs/images/demand.png" alt="Demand and pricing page"></a>
<br><b>Demand and pricing</b>: forecast against actual, error by method and level
</td>
</tr>
<tr>
<td width="50%" valign="top">
<a href="https://ritik7nehra.github.io/erp-supply-chain-intelligence/dashboard/"><img src="docs/images/migration.png" alt="Data migration page"></a>
<br><b>Data migration</b>: three mock loads and control totals
</td>
<td width="50%" valign="top">
<a href="https://ritik7nehra.github.io/erp-supply-chain-intelligence/dashboard/"><img src="docs/images/map.png" alt="Map page"></a>
<br><b>Map</b>: customer cities and vendors
</td>
</tr>
</table>

<details>
<summary><b>Request sorter</b>: should a request be handled by analytics, automation or AI?</summary>

[![Request sorter answering an example request](docs/images/sorter.png)](https://ritik7nehra.github.io/erp-supply-chain-intelligence/sorter/)

</details>

## Skills and technology

Every line points to the files that show it.

| Role | Skill | Proof |
|---|---|---|
| **Data analyst** | SQL: CTEs, window functions, ABC-XYZ, RFM, outlier checks | [`analysis/`](analysis/), [results](docs/analysis.md) |
| | Findings and recommendations for a decision maker | [findings memo](docs/findings.md) |
| | KPI definitions, Excel reconciliation with live formulas | [KPIs](docs/kpis.md), [workbook](outputs/reconciliation.xlsx) |
| **Analytics engineer** | dbt: staging and marts, macros, incremental model, data tests and unit tests | [`dbt/`](dbt/) |
| | Documentation and lineage | [data dictionary](docs/data_dictionary.md), `make lineage` |
| **BI developer** | A dashboard written from scratch in JavaScript and SVG, with filters, a map and dark mode | [`dashboards/src/`](dashboards/src/) |
| | Power BI: star schema, date table, DAX measures | [`dashboards/powerbi/`](dashboards/powerbi/) |
| **Data engineer** | Python pipeline that stops when totals do not reconcile | [`pipeline/`](pipeline/) |
| | Orchestration with Apache Airflow | [`orchestration/`](orchestration/) |
| | Snowflake: key-pair login, the same dbt project, column-by-column comparison | [loader](pipeline/load_snowflake.py), [comparison](outputs/snowflake/comparison.csv) |
| | CI with GitHub Actions, pytest and Node tests, ruff linting | [`ci.yml`](.github/workflows/ci.yml), [`tests/`](tests/) |
| **ERP and supply chain** | Migration: field mapping, cleansing, mock loads, cutover | [plan](docs/01_plan/), [load files](outputs/load_files/mock3/) |
| | EDI 850, 856 and 810 with a three-way match | [`edi/`](edi/) |
| | Material planning and stock allocation | [`mrp.py`](pipeline/mrp.py), [`allocate.py`](pipeline/allocate.py) |
| **Data science** | Demand forecasting with gradient boosting, scored as in the M5 competition | [`forecast.py`](pipeline/forecast.py) |
| | Price elasticity with Poisson regression | [`elasticity.py`](pipeline/elasticity.py) |
| | Text classification: TF-IDF and logistic regression, combined with rules | [`triage/`](triage/) |
| **Governance** | Data inventory, classification, quality scorecard, masked personal data | [`docs/07_governance/`](docs/07_governance/) |

Three things worth a minute: [why gross margin changed](docs/kpis.md#a-definition-that-changed),
[the SQL check that finds what the rules miss](docs/analysis.md#which-part-counts-look-like-typing-mistakes) and
[the test that two loads equal one full build](tests/test_incremental.py).

## What the SQL analysis found

Seven business questions, each answered by one query you can read. [Tables and notes](docs/analysis.md).

<!-- analysis:start -->

| Question | Answer | Query |
|---|---|---|
| [Which products deserve the closest planning? (ABC-XYZ)](docs/analysis.md#which-products-deserve-the-closest-planning-abc-xyz) | 44 of 215 products bring 80% of revenue, and 43 of those sell steadily: the natural ones to replenish automatically. | [SQL](analysis/01_abc_xyz_products.sql) |
| [Is revenue growing?](docs/analysis.md#is-revenue-growing) | Revenue over the twelve months was $51,353,629, 52% up on the twelve before, but single months move by -32% to +55%. | [SQL](analysis/02_sales_trend.sql) |
| [Do discounts explain the losses on reseller sales?](docs/analysis.md#do-discounts-explain-the-losses-on-reseller-sales) | Without any discount, reseller sales make 1.2% margin, and every discount band loses money. The price itself is the problem, and discounts make it worse. | [SQL](analysis/03_reseller_discounts.sql) |
| [How much do we depend on a few suppliers?](docs/analysis.md#how-much-do-we-depend-on-a-few-suppliers) | 13 of 86 vendors take half of all purchase spend. The largest, Superior Bicycles, takes 7.1% and had 5.25% of its goods rejected. | [SQL](analysis/04_vendor_concentration.sql) |
| [What will run out before a new delivery can arrive?](docs/analysis.md#what-will-run-out-before-a-new-delivery-can-arrive) | 121 products would run out before new stock could arrive. 49 have none left, and 71 are still marked Healthy, so their reorder points are too low. | [SQL](analysis/05_stock_that_runs_out.sql) |
| [Which store customers are we at risk of losing? (RFM)](docs/analysis.md#which-store-customers-are-we-at-risk-of-losing-rfm) | 124 store customers who used to order often have stopped (half of them more than 458 days ago). They brought 16.5% of store revenue. | [SQL](analysis/06_store_customer_segments.sql) |
| [Which part counts look like typing mistakes?](docs/analysis.md#which-part-counts-look-like-typing-mistakes) | All 6 lines flagged are planted "extra zero" errors, which none of the 33 rules caught. They are every one of those errors on part lists in use. On 30 new sets of random errors it found 214 of 220, and flagged no undamaged lines. | [SQL](analysis/07_part_counts_to_check.sql) |

<!-- analysis:end -->

## How it works

```mermaid
flowchart LR
    AW["AdventureWorks<br/>manufacturer"] --> OLD["Old ERP copy<br/>with planted errors"]
    OLD --> GATE["Rules, 3 mock loads,<br/>reconciliation gate"]
    GATE --> SAP["SAP-style tables"]
    subgraph WH["dbt warehouse on DuckDB and Snowflake, tested"]
        RAW["Raw"] --> STG["Staging"] --> MART["Marts"]
    end
    SAP --> RAW
    GATE -- "corrected history" --> RAW
    AW -- "costs, work orders" --> RAW
    M5["M5 Walmart<br/>retail sales"] --> RAW
    MART --> EDI["EDI<br/>850, 856, 810"]
    MART --> ML["Forecast, price,<br/>allocation, planning"]
    MART --> BI["Dashboard and<br/>BI extracts"]
    MART --> SQL["SQL analysis"]
    ML --> BI
    GATE --> GOV["Data inventory<br/>and scorecard"]
```

The two datasets are Microsoft's AdventureWorks sample (the manufacturer) and the M5 Walmart sales data (retail
demand). They share no products and are never joined.

How one warehouse table is built, as dbt draws it:

![Lineage of the sales order line table, from raw tables through staging to the fact table](docs/images/lineage.png)

## Check it yourself

Needs macOS or Linux, [uv](https://docs.astral.sh/uv/), Node 22 or newer, about 3 GB of free disk and 8 GB of free memory.

```bash
make setup-core
```

```bash
make data
```

```bash
make check
```

`make check` is the build-and-test step CI runs: it damages the data, migrates it, builds and tests the warehouse,
writes the EDI documents and the extracts, and runs every test. It leaves out the slow forecasting models.

<details>
<summary><b>Rebuild everything, forecasts included</b> (about 15 minutes)</summary>

```bash
make all
```

`make lineage` writes dbt's documentation and lineage graph to `dbt/target/lineage/static_index.html`.

`make setup` also creates the Airflow environment, after which `make airflow-test` runs the same steps through Airflow.

The repository does not hold the source data, the warehouse, the forecast file (`outputs/forecast/*.parquet`) or the
Power BI extracts (`dashboards/powerbi/data/`). `make data` downloads the sources and `make all` rebuilds the rest,
including the [results](#results) tables.

Thread and memory use are capped (`SCIP_THREADS`, default 6; `SCIP_MEMORY_LIMIT`, default 8GB).

</details>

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

Syntax errors in the generated documents: 0. Three-way match: 471 orders, 377 clean, 94 exceptions (44 billed for goods that failed inspection; 50 less shipped than ordered). [Three example orders](outputs/edi/); `make warehouse` writes them all.

</details>

<details>
<summary><b>Warehouse</b>: the largest table has 60 million rows</summary>

| Where | Result |
|---|---|
| DuckDB | 75 tables and views; largest `retail_marts.fct_daily_sales` with 60,034,810 rows |
| Last `dbt build` | 133 of 133 steps passed |
| Snowflake | 425 of 425 column checks on 18 mart tables matched DuckDB |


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

## The seven steps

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
The report and its screenshot were made before margin moved to the cost on the order date, so its margin card reads
8.5% where the same data now gives 11.4% ([why](docs/kpis.md#a-definition-that-changed)).

<details>
<summary><b>The Executive page</b> (all years together, before the margin change)</summary>

![Power BI Executive page](docs/images/powerbi_executive.png)

</details>

The [build guide](dashboards/powerbi/build_guide.md) lists the model and pages. It is written for Power BI Desktop; in
the service the tables were loaded from one Excel workbook instead of the CSV files.

## Open the outputs

| File | What it is |
|---|---|
| [`docs/findings.md`](docs/findings.md) | Three findings and what to do about each |
| [`docs/analysis.md`](docs/analysis.md) | Seven business questions, their SQL and their answers |
| [`docs/results.md`](docs/results.md) | Objectives and one paragraph per step |
| [`docs/kpis.md`](docs/kpis.md) · [`docs/data_dictionary.md`](docs/data_dictionary.md) | What each number and column means |
| [`reconciliation.xlsx`](outputs/reconciliation.xlsx) | Source-to-load reconciliation, with formulas |
| [`cutover_checklist.xlsx`](outputs/cutover_checklist.xlsx) | Go-live plan |
| [`load_files/mock3/`](outputs/load_files/mock3/) | SAP-style load files from the last rehearsal. The customer file (`KNA1.csv`) holds names and addresses, so it is not published; `make prepare` writes it |
| [`edi/`](outputs/edi/) | Three example orders as 850, 856 and 810 documents, and the match exceptions; `make warehouse` writes every document |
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

- Margin is at standard cost, not actual cost.
- Delivery performance cannot be analysed: every sale in AdventureWorks ships before it is due, and so does every
  completed purchase. No on-time KPI is reported.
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
only in the legacy database and the ERP customer load file, never in the warehouse, dashboard, BI extracts or any
committed file; tests check this. The people in AdventureWorks are made up. The raw AdventureWorks download still
contains the excluded tables.

[Back to top](#erp-migration-and-supply-chain-intelligence-platform)
