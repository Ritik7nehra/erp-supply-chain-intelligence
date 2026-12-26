# ERP migration and supply chain intelligence platform

A manufacturer is replacing its ERP. Its material, bill of materials and stock data is bad, so stock levels,
orders and prices are wrong. This project checks and migrates that data, builds a warehouse on it, exchanges EDI
documents, forecasts demand, reports, and governs the result.

It uses two public datasets that share no products and are never joined: Microsoft's AdventureWorks sample (the
manufacturer) and the M5 Walmart sales data (retail demand).

**Start with [docs/results.md](docs/results.md)**, then read [what not to trust](#read-before-quoting-a-number).

## Run it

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

Then open `dashboards/supply_chain_dashboard.html` and `triage/web/index.html` in a browser. Neither needs a
server. `make airflow-test` runs the same steps through Airflow.

The repository does not hold the source data, the warehouse, the forecast file (`outputs/forecast/*.parquet`) or the
Power BI extracts (`dashboards/powerbi/data/`). `make data` downloads the sources and `make all` rebuilds the rest.

Thread and memory use are capped (`SCIP_THREADS`, default 6; `SCIP_MEMORY_LIMIT`, default 8GB).

## Snowflake

The same dbt project also builds on Snowflake. It has been run there: the dbt tests passed, and the column-by-column
comparison with the local warehouse matched in full (`outputs/snowflake/comparison.csv`). To repeat it, after `make all`:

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

## Power BI

A five-page report (Executive, Supply, Retail, Map, Self-service) has been built from the extracts in the Power BI
service, in the browser. It sits in a private workspace, so it is not in this repository. The totals and main bar charts
were compared with the extracts and matched; the map's bubble sizes were not checked. The headline cards show all years
together, while the HTML dashboard's show twelve months, and `theme.json` has not been applied.

The [build guide](dashboards/powerbi/build_guide.md) lists the model and pages. It is written for Power BI Desktop; in
the service the tables were loaded from one Excel workbook instead of the CSV files.

## The seven steps

| Step | Where | What is here | What is not |
|---|---|---|---|
| 1. Plan | `docs/01_plan/` | Requirements, process flows, source-to-target mapping, rules, backlog CSV; the backlog is also in a Jira project | Jira was loaded after the work was done, not used to run it; nothing in Confluence |
| 2. Migrate | `pipeline/`, `outputs/` | Deliberate errors with a ledger, rules, 3 mock loads, reconciliation and cutover workbooks | SAP-*style* tables; nothing loaded into SAP |
| 3. Model | `dbt/`, `orchestration/` | DuckDB warehouse, dbt models and tests, Airflow DAGs; also built on Snowflake | Not run on BigQuery; Airflow does not schedule the Snowflake run |
| 4. Integrate | `edi/` | EDI 850, 856, 810 writer, parser, validator and three-way match in JavaScript | Not checked by a trading partner or a commercial validator |
| 5. Predict | `pipeline/forecast.py`, `elasticity.py`, `allocate.py`, `mrp.py` | Forecast, price sensitivity, stock allocation, material planning | No price experiments |
| 6. Report | `dashboards/` | Self-contained dashboard with map; CSV extracts, DAX and guides for Power BI and Looker Studio; a Power BI report was also built online | The Power BI report file is not here; no Looker Studio report was built |
| 7. Govern, apply AI | `triage/`, `docs/07_governance/` | Data inventory, quality scorecard, policy, request sorter, ServiceNow scripts | ServiceNow scripts never ran in ServiceNow |

## Read before quoting a number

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
