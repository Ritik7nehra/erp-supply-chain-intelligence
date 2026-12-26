# Requirements: ERP migration and supply chain intelligence

## 1. Background

Adventure Works Cycles (the fictional company in Microsoft's AdventureWorks sample) is replacing its ERP. Its material, bill of materials (BOM) and inventory data contains errors that lead to wrong stock levels, late orders and poor pricing. The project cleans and migrates that data into SAP-style tables, then uses it to forecast demand and support decisions.

A second, separate subject area uses the M5 Walmart sales data for demand forecasting, price sensitivity and stock allocation. The two sources share no products, so they are kept apart in one warehouse and are never joined.

## 2. Objectives and success measures

| # | Objective | Measure | Target |
|---|---|---|---|
| O1 | Migrate master data, stock and open orders without losing records | Unexplained rows in reconciliation | 0 |
| O2 | Find bad data before go-live | Share of injected errors caught by rules | Report it; at least 80% |
| O3 | Load accurate data | Field accuracy of the final mock load | At least 99.9% |
| O4 | Forecast 28 days of store demand better than simple methods | WRMSSE on the M5 evaluation window | Below the seasonal naive baseline |
| O5 | Support pricing and allocation decisions | Elasticity and allocation reports with stated uncertainty | Delivered |
| O6 | Make data ownership and quality visible | Data inventory and quality scorecard | Delivered |

## 3. Scope

**In scope:** material master, BOMs, routings and work centres, vendors, purchasing info records, customers, stock balances, open purchase orders, open sales orders, a warehouse, EDI 850/856/810, forecasting, dashboards, governance.

**Out of scope:** finance and controlling, human resources, payment card data, passwords, product photos and documents (not extracted at all), production of closed order history into the new ERP (history goes to the warehouse only).

## 4. Stakeholders (roles; no real people)

| Role | Cares about | Signs off |
|---|---|---|
| Project sponsor | Go-live date, risk | Go / no-go |
| Data lead | Reconciliation, quality | Each mock load |
| Data stewards (materials, vendors, customers) | Corrections | Record fixes and waivers |
| Procurement lead | Vendors, info records, open POs | Purchasing data |
| Warehouse lead | Stock accuracy | Cycle count |
| Engineering lead | BOMs and routings | BOM review |
| Commercial lead | Prices, customers | Price list |

## 5. Functional requirements

| ID | Requirement | Where it is built | How it is checked |
|---|---|---|---|
| FR-01 | Extract source tables with types preserved and fail on any unreadable value | `pipeline/extract_aw.py` | Load raises on cast loss |
| FR-02 | Inject known errors into a copy of the source and record each one | `pipeline/inject.py` | `tests/test_quality.py` |
| FR-03 | Check data against written business rules | `pipeline/dq_rules.py` | `tests/test_quality.py` |
| FR-04 | Report the share of injected errors caught, by type | `pipeline/score.py` | `tests/test_quality.py` |
| FR-05 | Run three mock loads: as is, with cleansing, with steward corrections | `pipeline/migrate.py` | `tests/test_migration.py` |
| FR-06 | Account for every source row and each control total | `pipeline/migrate.py` | `tests/test_migration.py` |
| FR-07 | Produce a reconciliation workbook and cutover checklist | `pipeline/reports_excel.py` | `tests/test_reports.py` |
| FR-08 | Build a tested warehouse with scheduled runs | `dbt/`, `orchestration/dags/` | `dbt test`, DAG test run |
| FR-09 | Create and validate EDI 850, 856 and 810 documents and match them | `edi/` | `edi/test/` |
| FR-10 | Forecast item-store demand 28 days ahead | `pipeline/forecast.py` | Backtest against held-out days |
| FR-11 | Estimate price sensitivity with confidence intervals | `pipeline/elasticity.py` | `tests/test_predict.py` |
| FR-12 | Allocate limited stock across stores | `pipeline/allocate.py` | `tests/test_predict.py` |
| FR-13 | Executive and self-service dashboards, with a map | `pipeline/dashboard.py`, `dashboards/` | Opened in a browser |
| FR-14 | Data inventory and quality scorecard | `pipeline/governance.py` | `tests/test_governance.py` |
| FR-15 | Sort incoming requests into AI, automation or analytics | `triage/` | `tests/test_triage.py`, `triage/test/` |

## 6. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-01 | Every run is repeatable: one random seed, pinned package versions. |
| NFR-02 | The full pipeline runs on one laptop and limits its own threads and memory. |
| NFR-03 | No personal data beyond what the migration needs; dashboards show no individual customer names. |
| NFR-04 | The error ledger is never readable by the quality rules or the migration's correction logic. |
| NFR-05 | Figures in documents and dashboards are generated from pipeline outputs, not typed in. |

## 7. Data quality rules

The rules are listed in [data_quality_rules.md](data_quality_rules.md), generated from the code that runs them.

## 8. Assumptions and constraints

- AdventureWorks has no base unit of measure per material. It is derived from how each material is used in BOMs, else "EA".
- No plant structure exists, so all data is loaded to one plant (1000).
- Cutover date is 2025-06-30/07-01 in the sample data's own calendar; open orders are those not shipped by then.
- SAP-style means a simplified subset of real SAP tables with their field names. It has not been loaded into an SAP system.
- Snowflake, BigQuery, Power BI, Looker Studio, Jira, Confluence and ServiceNow need accounts. Local equivalents are built, with import files or configuration for the real products. Three have been used since: Snowflake runs the same dbt project, Jira holds the backlog, loaded after the build, and Power BI holds a report made from the extracts. Nothing has been run in the others.

## 9. Risks

| ID | Risk | Likelihood | Impact | Response |
|---|---|---|---|---|
| R1 | Errors that look plausible pass every rule | High | High | Count high-value stock; engineering BOM review; pricing review |
| R2 | Automatic cleansing hides a real error | Medium | High | Every derived value is reviewed by a steward |
| R3 | Unit conversions are missing for vendor prices in cartons or cases | High | Medium | Derive cost only when units match; list the rest as open findings |
| R4 | Legacy changes after the final extract | Medium | High | Change freeze two days before go-live |
| R5 | Reconciliation balances while values are wrong | Medium | High | Control totals and field-level comparison, not row counts alone |
| R6 | Forecast or elasticity read as causal fact | Medium | Medium | Publish uncertainty, baselines and limits next to results |
