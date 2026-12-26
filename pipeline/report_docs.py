"""Write the result documents from the pipeline's own outputs (NFR-05).

    python -m pipeline.report_docs

Nothing here is typed in by hand: rerun the pipeline and the figures follow.
The sentences that interpret the figures are conditional where a different run
could make them untrue.
"""
from __future__ import annotations

import json
from collections import Counter

import numpy as np
import pandas as pd

from .config import DOCS, OUTPUTS, ROOT, WAREHOUSE_DB, connect, scalar
from .dq_rules import RULES
from .m5data import HORIZON
from .wrmsse import PUBLISHED

MIGRATION = OUTPUTS / "migration"
README = ROOT / "README.md"
# README blocks this module writes, each between a pair of markers.
HEADLINE = ("<!-- headline:start -->", "<!-- headline:end -->")
RESULTS = ("<!-- results:start -->", "<!-- results:end -->")
ANALYSIS = ("<!-- analysis:start -->", "<!-- analysis:end -->")
MOCK_CHANGES = {1: "Load the legacy extract as it is", 2: "Add automated cleansing",
                3: "Add steward corrections and a cycle count"}


def read_json(path) -> dict:
    value = json.loads(path.read_text())
    return value[0] if isinstance(value, list) else value


def money(value: float) -> str:
    text = f"${abs(value):,.0f}"
    return f"-{text}" if value <= -0.5 else text


def markdown_table(headers: list[str], rows) -> str:
    def cell(value) -> str:
        if value is None or (isinstance(value, float) and pd.isna(value)):
            return ""
        if isinstance(value, float):
            return f"{value:,.0f}" if value.is_integer() or abs(value) >= 1000 else f"{value:,.4g}"
        if isinstance(value, int):
            return f"{value:,}"
        return str(value).replace("|", "\\|")

    head = "| " + " | ".join(headers) + " |\n|" + "---|" * len(headers) + "\n"
    return head + "".join("| " + " | ".join(cell(v) for v in row) + " |\n" for row in rows)


def facts() -> dict:
    """Every number the documents quote, gathered in one place."""
    found = {
        "detection": read_json(OUTPUTS / "detection_summary.json"),
        "forecast": read_json(OUTPUTS / "forecast" / "summary.json"),
        "elasticity": read_json(OUTPUTS / "elasticity" / "summary.json"),
        "allocation": read_json(OUTPUTS / "allocation" / "summary.json"),
        "mrp": read_json(OUTPUTS / "mrp" / "summary.json"),
        "edi": read_json(OUTPUTS / "edi" / "summary.json"),
        "triage": read_json(OUTPUTS / "triage" / "metrics.json"),
        "mocks": pd.read_csv(MIGRATION / "mock_summary.csv").set_index("mock"),
    }
    from . import analysis, findings  # both use this module's formatting, so they are imported here

    con = connect(WAREHOUSE_DB, read_only=True)
    found["analysis"] = analysis.run_all(con)
    found["channels"] = findings.channel_margin(con)["channels"]
    tables = con.execute("SELECT table_schema, table_name FROM information_schema.tables "
                         "WHERE table_schema <> 'main' ORDER BY 1, 2").fetchall()
    found["warehouse"] = [(f"{s}.{t}", scalar(con, f'SELECT count(*) FROM "{s}"."{t}"')) for s, t in tables]
    con.close()
    run_results = ROOT / "dbt" / "target" / "run_results.json"
    if run_results.exists():
        last = json.loads(run_results.read_text())
        if last["args"]["which"] == "build":  # `dbt test` or `docs generate` leave a different count behind
            found["dbt"] = dict(Counter(r["status"] for r in last["results"]))
    comparison = OUTPUTS / "snowflake" / "comparison.csv"
    if comparison.exists():
        checks = pd.read_csv(comparison)
        found["snowflake"] = {"measures": len(checks), "matched": int(checks["match"].sum()),
                              "tables": int(checks["table"].nunique())}
    return found


def snowflake_note(f: dict) -> str:
    """Said only when a comparison from a real Snowflake run is on disk."""
    s = f.get("snowflake")
    if not s:
        return ""
    return (f" The same dbt project was also built on Snowflake: {s['matched']} of {s['measures']} column-level "
            f"checks across {s['tables']} mart tables matched the DuckDB warehouse.")


# -- step 2 --------------------------------------------------------------------
def mock_load_log(f: dict) -> str:
    mocks = f["mocks"]
    summary = [(m, MOCK_CHANGES[m], int(r.source_rows), int(r.loaded_rows), int(r.rejected_rows), int(r.unexplained_rows),
                int(r.open_findings), int(r.missing_records), int(r.extra_records), int(r.wrong_fields),
                f"{r.field_accuracy_pct}%") for m, r in mocks.iterrows()]

    control = pd.read_csv(MIGRATION / "control.csv")
    totals = [(r.control_total, round(r.legacy_value, 2), round(r.loaded_value, 2), round(r.true_value, 2))
              for r in control[control["mock"] == control["mock"].max()].itertuples()]

    names = {r.id: r.name for r in RULES}
    rejects = pd.read_csv(MIGRATION / "rejects.csv")
    reasons: Counter = Counter()
    for r in rejects.itertuples():
        for reason in str(r.reason).split("; "):
            reasons[(r.mock, names.get(reason, reason))] += 1
    reject_rows = sorted(((m, why, n) for (m, why), n in reasons.items()), key=lambda x: (x[0], -x[2], x[1]))

    open_findings = pd.read_csv(MIGRATION / "open_findings_mock3.csv")
    waivers = [(rule, names[rule], table, severity, len(group)) for (rule, table, severity), group
               in open_findings.groupby(["rule_id", "table_name", "severity"])]

    by_type = pd.read_csv(OUTPUTS / "detection_by_type.csv")
    d = f["detection"]
    return "\n".join([
        "# Mock load log",
        "",
        "Generated by `python -m pipeline.report_docs`. The workbook version, with formulas, is "
        "`outputs/reconciliation.xlsx`; the go-live plan is `outputs/cutover_checklist.xlsx`.",
        "",
        "## The three rehearsals",
        "",
        markdown_table(["Mock", "What changed", "Source rows", "Loaded", "Rejected", "Unexplained",
                        "Open findings", "Missing", "Extra", "Wrong fields", "Field accuracy"], summary),
        "Missing, extra and wrong fields compare each load with a load of the undamaged extract.",
        "",
        "The steward is **simulated**: for a flagged record it looks up the undamaged extract, standing in "
        "for a person checking source documents. It never reads the error ledger and never touches a record "
        "no rule flagged. A real steward would be slower and would get some of these wrong.",
        "",
        "## Control totals after the last mock",
        "",
        markdown_table(["Control total", "Legacy (damaged)", "Loaded", "True"], totals),
        "## Why records were rejected",
        "",
        "One record can have several reasons.",
        "",
        markdown_table(["Mock", "Reason", "Records"], reject_rows),
        "## Still open after mock 3 (needs a signed waiver)",
        "",
        markdown_table(["Rule", "What it checks", "Table", "Severity", "Records"], waivers),
        "## How much of the deliberate damage the rules caught",
        "",
        f"{d['caught']} of {d['injected']} injected errors were caught ({d['detection_pct']}%). Over "
        f"{d['seeds']} different random damage sets the figure ran from {d['detection_min']}% to "
        f"{d['detection_max']}%. Of the errors designed to be detectable, {d['detectable_caught_pct']}% were "
        f"caught. {d['knock_on_findings']} extra findings were knock-on effects of injected errors and "
        f"{d['false_alarms']} were false alarms (at most {d['false_alarms_max']} in any damage set).",
        "",
        "The same author wrote the error types and the rules, so this measures whether the rules do what "
        "they were meant to, not how they would fare against unknown real-world errors.",
        "",
        markdown_table(["Error type", "Designed as", "Injected", "Caught", "Caught %"],
                       by_type.itertuples(index=False)),
    ])


# -- step 5 --------------------------------------------------------------------
def prediction_results(f: dict) -> str:
    fc, el, al, mrp = f["forecast"], f["elasticity"], f["allocation"], f["mrp"]
    metrics = pd.read_csv(OUTPUTS / "forecast" / "metrics.csv")
    holdout = metrics[metrics.role == "holdout"].sort_values("wrmsse")
    scores = [(r.model, round(r.wrmsse, 4), round(r.mae, 3), round(r.rmse, 3), round(r.bias_pct, 2))
              for r in holdout.itertuples()]
    levels = pd.read_csv(OUTPUTS / "forecast" / "wrmsse_by_level.csv")
    level_rows = [[r[0]] + [round(v, 3) for v in r[1:]] for r in levels.itertuples(index=False)]
    gap = max(abs(levels[name] - np.array(values)).max() for name, values in PUBLISHED.items())
    scorer_check = (
        "**Scorer check:** the naive and seasonal naive scores equal the ones the M5 organisers published for "
        "this window at all 12 levels, to three decimals." if gap < 0.0006 else
        f"**Scorer check failed:** naive scores differ from the published M5 values by up to {gap:.4f}.")
    pooled = pd.read_csv(OUTPUTS / "elasticity" / "department_pooled.csv")
    everything = pooled[(pooled["sample"] == "all listed weeks")].pivot(index="dept_id", columns="period",
                                                                        values="elasticity")
    everything = everything.round(2)
    full = pooled[(pooled["sample"] == "all listed weeks") & (pooled.period == "all")].set_index("dept_id")
    elastic_rows = [(dept, everything.loc[dept, "all"],
                     f"{full.loc[dept, 'ci_low']:.2f} to {full.loc[dept, 'ci_high']:.2f}",
                     everything.loc[dept, "first half"], everything.loc[dept, "second half"])
                    for dept in everything.index]
    comparison = pd.read_csv(OUTPUTS / "allocation" / "comparison.csv")
    best_gain = max(al["optimised_vs_by_forecast_pct"].values())
    allocation_reading = (
        "Against splitting stock in proportion to the forecast, the optimiser gains almost nothing "
        f"(at most {best_gain}%), because shelf prices barely differ between stores. The value here comes from "
        "the forecast, not the optimiser." if best_gain < 0.5 else
        f"The optimiser beats a split in proportion to the forecast by up to {best_gain}%.")
    improvement = 100 * (1 - fc["holdout_wrmsse"] / fc["best_baseline_wrmsse"])
    return "\n".join([
        "# Forecast, price sensitivity, allocation and material planning",
        "",
        "Generated by `python -m pipeline.report_docs`.",
        "",
        "## Demand forecast (M5, 28 days ahead, item by store)",
        "",
        f"Holdout {fc['holdout_window']}: WRMSSE **{fc['holdout_wrmsse']}** for the {fc['chosen']}, against "
        f"{fc['best_baseline_wrmsse']} for the best simple method ({fc['best_baseline']}), "
        f"{improvement:.1f}% lower. Lower is better.",
        "",
        markdown_table(["Method", "WRMSSE", "MAE", "RMSE", "Bias %"], scores),
        f"The method was chosen on {fc['validation_windows']} earlier 28-day windows, not on the holdout. "
        "**The holdout was still looked at more than once**: the ensemble was added after a first holdout "
        f"score of the best single model ({fc['best_single']}, {fc['best_single_holdout_wrmsse']}) had been seen. "
        f"On validation the ensemble ({fc['validation_wrmsse']['ensemble']}) and that model "
        f"({fc['validation_wrmsse'][fc['best_single']]}) are close, so treat the holdout gap between them "
        "with caution.",
        "",
        scorer_check,
        "",
        "### By level of the M5 hierarchy",
        "",
        markdown_table(list(levels.columns), level_rows),
        "## Price sensitivity",
        "",
        "Elasticity is the percentage change in units for a 1% change in price. These are estimates from "
        "observed prices, not from price experiments, so they are not proof of cause.",
        "",
        "### By department (the estimate to use)",
        "",
        markdown_table(["Department", "Elasticity", "95% interval", "First half", "Second half"], elastic_rows),
        f"{el['department_halves_negative_pct']}% of {el['department_estimates_checked']} half-period estimates "
        "are negative, but their size can differ a lot between halves. Use the direction and rough size only.",
        "",
        "### By item (not reliable)",
        "",
        f"{el['items_estimated']:,} of {el['items_total']:,} items could be estimated; median "
        f"{el['median_elasticity']}, {el['share_negative_pct']}% negative. Estimates from the two halves of "
        f"history have a rank correlation of {el['stability_rank_correlation']} and agree in sign "
        f"{el['stability_same_sign_pct']}% of the time, which is close to chance. **Do not price single items "
        "from these.** The department model was added after this was found.",
        "",
        "## Stock allocation across stores",
        "",
        "Weekly supply of each item split across stores, scored against what actually sold in the holdout.",
        "",
        markdown_table(["Supply", "Method", "Units sent", "Units sold", "Revenue", "Sales lost", "Left over",
                        "Sell-through %", "% of perfect foresight"], comparison.itertuples(index=False)),
        allocation_reading,
        "",
        "## Material planning: what bad data would have cost",
        "",
        f"{mrp['months_of_demand']} months of demand for {mrp['finished_products_with_demand']} finished products "
        f"exploded through the BOMs. Planned value with correct data: {money(mrp['planned_value_true'])}.",
        "",
        markdown_table(["Data used", "Items planned wrongly", "Over-ordered", "Under-ordered",
                        "Wrong items with no cost", "BOM lines skipped as loops"],
                       [(label, d["items_planned_wrong"], money(d["over_order_value"]),
                         money(d["under_order_value"]), d["items_wrong_with_no_cost"],
                         d["bom_lines_skipped_as_loops"])
                        for label, d in (("Legacy extract", mrp["legacy"]), ("After migration", mrp["migrated"]))]),
        "Items with no cost are not valued, so the money columns understate the error.",
    ])


# -- overview ------------------------------------------------------------------
def overview(f: dict) -> str:
    mocks, fc, edi, triage = f["mocks"], f["forecast"], f["edi"], f["triage"]["test"]
    final = mocks.loc[mocks.index.max()]
    dbt = f.get("dbt", {})
    passed = dbt.get("pass", 0) + dbt.get("success", 0)
    checks = f"{passed} of {sum(dbt.values())} steps passed" if dbt else "not run"
    biggest = max(f["warehouse"], key=lambda t: t[1])
    documents = ", ".join(f"{edi['documents'][kind]:,} x {kind}" for kind in ("850", "856", "810"))
    objectives = [
        ("O1", "Rows unaccounted for in reconciliation", "0", int(mocks.unexplained_rows.sum())),
        ("O2", "Injected errors caught by the rules", "at least 80%", f"{f['detection']['detection_pct']}%"),
        ("O3", "Field accuracy of the final mock load", "at least 99.9%", f"{final.field_accuracy_pct}%"),
        ("O4", "Forecast WRMSSE below seasonal naive", f"below {fc['seasonal_naive_wrmsse']}", fc["holdout_wrmsse"]),
    ]
    scorecard = pd.read_csv(OUTPUTS / "governance" / "quality_scorecard.csv")
    now = scorecard[scorecard.stage != "as extracted"]
    return "\n".join([
        "# Results",
        "",
        "Generated by `python -m pipeline.report_docs`.",
        "",
        "## Objectives",
        "",
        markdown_table(["#", "Measure", "Target", "Result"], objectives),
        "## By step",
        "",
        "**1. Plan.** [Requirements](01_plan/requirements.md), [process flows](01_plan/process_flows.md), "
        "[source-to-target mapping](01_plan/source_to_target_mapping.md), "
        "[data quality rules](01_plan/data_quality_rules.md), [backlog](01_plan/jira_backlog.csv) "
        "(imported into Jira after the build).",
        "",
        f"**2. Migrate.** {len(mocks)} mock loads; the last loads {int(final.loaded_rows):,} of "
        f"{int(final.source_rows):,} rows with {int(final.rejected_rows)} rejects. "
        "[Mock load log](02_migration/mock_load_log.md).",
        "",
        f"**3. Model.** {len(f['warehouse'])} warehouse tables and views, the largest {biggest[0]} with {biggest[1]:,} rows. "
        f"Last `dbt build`: {checks}.{snowflake_note(f)}",
        "",
        f"**4. Integrate.** {documents}; {edi['matchExceptions']} order-to-invoice exceptions found. "
        f"{edi['caught']} of {edi['injected']} deliberately broken documents caught.",
        "",
        f"**5. Predict.** Forecast WRMSSE {fc['holdout_wrmsse']} against {fc['best_baseline_wrmsse']} for the best "
        "simple method. [Forecast, price, allocation and planning results](05_predict/results.md).",
        "",
        "**6. Report.** `dashboards/supply_chain_dashboard.html` opens in any browser.",
        "",
        f"**7. Govern and apply AI.** [Data inventory and scorecard](07_governance/data_inventory.md), "
        f"[policy](07_governance/governance_policy.md). Domain quality scores now run from "
        f"{now.score_pct.min()}% to {now.score_pct.max()}%. The request sorter answered "
        f"{triage['answered_pct']}% of {triage['requests']} test requests and was right on "
        f"{triage['accuracy_when_answered_pct']}% of those (same author wrote rules and tests).",
    ])


# -- portfolio -----------------------------------------------------------------
def portfolio(f: dict) -> str:
    snow = f.get("snowflake")
    ran_snow = bool(snow) and snow["matched"] == snow["measures"]
    not_used = ["Confluence", *([] if ran_snow else ["Snowflake"]), "BigQuery", "Looker Studio", "ServiceNow"]
    backlog = Counter(pd.read_csv(DOCS / "01_plan" / "jira_backlog.csv")["Issue Type"])
    snow_bullet = (f"\n- Ran the same dbt project on Snowflake and DuckDB; all {snow['measures']} column-level checks on "
                   f"the {snow['tables']} mart tables matched." if ran_snow else "")
    snow_question = ("""
**What did you have to change to run it on Snowflake?**
Queries that behave differently there: `concat_ws` returns NULL if any part is NULL, the daily sales unpivot
needs an explicit column list, date differences use `datediff`, filtered averages became `case` expressions, and
ratios are cast to double so both databases round alike. Then every mart was compared column by column.
""" if ran_snow else "")
    d, fc, mocks, mrp = f["detection"], f["forecast"], f["mocks"], f["mrp"]
    final = mocks.loc[mocks.index.max()]
    biggest = max(f["warehouse"], key=lambda t: t[1])
    improvement = 100 * (1 - fc["holdout_wrmsse"] / fc["best_baseline_wrmsse"])
    return f"""# Portfolio notes

Generated by `python -m pipeline.report_docs`. Before using any line: run the project, read the code behind
it, and keep only what you can explain. Do not list {", ".join(not_used)} or SAP as
used: this project has files prepared for some of them but ran in none of them. Jira holds the backlog only,
loaded after the work was finished: say you set up the backlog there, not that you ran the project in it.
The Power BI report was also made afterwards: list Power BI only once you can explain its pages and measures.

## Resume bullets

- Rehearsed an ERP data migration in Python and SQL (SAP-style tables, {len(mocks)} mock loads, full row and
  value reconciliation), reaching {final.field_accuracy_pct}% field accuracy on a deliberately damaged copy of
  AdventureWorks.
- Wrote {len(RULES)} data quality rules that caught {d['detection_pct']}% of {d['injected']} injected errors, and
  measured what those errors would have done to material planning ({money(mrp['legacy']['over_order_value'])}
  over-ordered before migration, {money(mrp['migrated']['over_order_value'])} after).
- Built a dbt warehouse on DuckDB (largest table {biggest[1] / 1e6:.0f} million rows) with tests and Airflow DAGs.{snow_bullet}
- Forecast 28-day store demand on the M5 data with WRMSSE {fc['holdout_wrmsse']}, {improvement:.0f}% below the best
  simple method.
- Generated and validated EDI 850/856/810 in JavaScript with three-way matching.
- Set up the project backlog in Jira: {backlog['Epic']} epics and {backlog['Story']} user stories with priorities and story points.

## Questions you should expect
{snow_question}
**Your data was clean and you broke it yourself. What does the catch rate prove?**
That the rules do what they were written to do, on error types I chose. It says little about unknown errors.
Some types were designed to slip through (a plausible but wrong quantity), and they did.

**Who was the data steward?**
Simulated: a lookup into the undamaged extract, only for records a rule flagged. In a real project that is
people and documents, and it is usually the slow part.

**Why did accuracy stop short of 100%?**
Errors no rule can see. A cycle count of the highest-value and highest-quantity bins catches some stock errors;
BOM quantities need an engineer.

**Your optimiser barely beats a simple split. Why keep it?**
It should not be kept as it stands. Prices are nearly the same in every store, so splitting by forecast is
already close to optimal. It would matter with store-specific prices, margins or transport costs.

**Can you price items from your elasticities?**
No. Item estimates do not reproduce between halves of the history. Department estimates are consistently
negative but vary in size. A price test would be needed.

**Did you tune on the test set?**
Model choice used earlier windows only, but I saw a holdout score before adding the ensemble, so the holdout is
no longer a clean test of that decision.

**What would you do next with a real company?**
Get real error history to replace invented errors, reconcile with finance, add unit conversions for vendor
prices, run the EDI files past a trading partner's validator, and test the dashboard with the people meant to
use it.
"""


# -- README --------------------------------------------------------------------
def collapsed(title: str, headline: str, *body: str) -> str:
    """GitHub shows the one line and opens the rest on a click."""
    return "\n".join(["<details>", f"<summary><b>{title}</b>: {headline}</summary>", "", *body, "", "</details>", ""])


def readme_results(f: dict) -> str:
    mocks, detection, fc, edi, mrp = f["mocks"], f["detection"], f["forecast"], f["edi"], f["mrp"]
    elastic, allocation, triage = f["elasticity"], f["allocation"], f["triage"]
    first, final = mocks.loc[mocks.index.min()], mocks.loc[mocks.index.max()]
    unexplained = int(mocks.unexplained_rows.sum())
    goals = [
        (unexplained == 0, "Rows lost without a reason during migration", "0", unexplained),
        (detection["detection_pct"] >= 80, "Planted errors caught by the rules", "at least 80%",
         f"{detection['detection_pct']}%"),
        (final.field_accuracy_pct >= 99.9, "Field accuracy of the last mock load", "at least 99.9%",
         f"{final.field_accuracy_pct}%"),
        (fc["holdout_wrmsse"] < fc["seasonal_naive_wrmsse"], "Forecast error (WRMSSE, lower is better)",
         f"below {fc['seasonal_naive_wrmsse']}", fc["holdout_wrmsse"]),
    ]

    loads = [(int(m), MOCK_CHANGES[m], int(r.loaded_rows), int(r.rejected_rows), int(r.open_findings),
              int(r.wrong_fields), f"{r.field_accuracy_pct}%") for m, r in mocks.iterrows()]
    control = pd.read_csv(MIGRATION / "control.csv")
    totals = [(r.control_total, round(r.legacy_value, 2), round(r.loaded_value, 2), round(r.true_value, 2))
              for r in control[control["mock"] == control["mock"].max()].itertuples()]

    scorecard = pd.read_csv(OUTPUTS / "governance" / "quality_scorecard.csv")
    scores = scorecard.pivot(index="domain", columns="stage", values="score_pct")
    before, after = "as extracted", "after cleansing and stewardship"
    failing = scorecard[scorecard.stage == after].set_index("domain").records_failed
    quality = [(domain, f"{r[before]}%", f"{r[after]}%", int(failing[domain]))
               for domain, r in scores.dropna(subset=[before, after]).iterrows()]
    once = ", ".join(f"{r.domain} {r.score_pct}%" for r in scorecard[scorecard.stage == "current"].itertuples())
    misses = (" Every miss is a kind of error designed to be hard or impossible to see."
              if detection["detectable_caught_pct"] == 100 else "")

    legacy, migrated = mrp["legacy"], mrp["migrated"]
    planning = [(label, d["items_planned_wrong"], money(d["over_order_value"]), money(d["under_order_value"]))
                for label, d in (("Old ERP data", legacy), ("After migration", migrated))]
    planning_headline = (
        f"over-ordering fell from {money(legacy['over_order_value'])} to {money(migrated['over_order_value'])}"
        if migrated["over_order_value"] < legacy["over_order_value"] else "old data against migrated data")

    metrics = pd.read_csv(OUTPUTS / "forecast" / "metrics.csv")
    holdout = metrics[metrics.role == "holdout"].sort_values("wrmsse")
    worst = holdout.wrmsse.max()
    methods = [(f"**{r.model}**" if r.model == fc["chosen"] else r.model, f"{r.wrmsse:.3f}",
                "█" * max(1, round(30 * r.wrmsse / worst))) for r in holdout.itertuples()]
    improvement = 100 * (1 - fc["holdout_wrmsse"] / fc["best_baseline_wrmsse"])

    pooled = pd.read_csv(OUTPUTS / "elasticity" / "department_pooled.csv")
    departments = [(r.dept_id, f"{r.elasticity:.2f}", f"{r.ci_low:.2f} to {r.ci_high:.2f}") for r in
                   pooled[(pooled["sample"] == "all listed weeks") & (pooled.period == "all")].itertuples()]

    comparison = pd.read_csv(OUTPUTS / "allocation" / "comparison.csv")
    matched = comparison[comparison.scenario.str.startswith("matched")]
    splits = [(r.method, money(r.revenue), f"{r.lost_sales_units:,}", f"{r.revenue_vs_perfect_pct}%")
              for r in matched.itertuples()]
    best_gain = max(allocation["optimised_vs_by_forecast_pct"].values())
    allocation_headline = ("the forecast helps, the optimiser adds almost nothing" if best_gain < 0.5 else
                           f"the optimiser adds up to {best_gain}%")

    kinds = {"850": "Purchase order", "856": "Ship notice", "810": "Invoice"}
    documents = [(kind, name, f"{edi['documents'][kind]:,}") for kind, name in kinds.items()]
    reasons = {"SHIP-SHORT": "less shipped than ordered", "BILL-REJECTED": "billed for goods that failed inspection"}
    exceptions = "; ".join(f"{n} {reasons.get(code, code)}" for code, n in edi["exceptionsByCode"].items())

    dbt = f.get("dbt", {})
    passed = dbt.get("pass", 0) + dbt.get("success", 0)
    build = f"{passed} of {sum(dbt.values())} steps passed" if dbt else "not run"
    biggest = max(f["warehouse"], key=lambda t: t[1])
    snow = f.get("snowflake")
    platforms = [("DuckDB", f"{len(f['warehouse'])} tables and views; largest `{biggest[0]}` with {biggest[1]:,} rows"),
                 ("Last `dbt build`", build)]
    if snow:
        platforms.append(("Snowflake", f"{snow['matched']} of {snow['measures']} column checks on "
                                       f"{snow['tables']} mart tables matched DuckDB"))

    sorter = [(label, f"{triage[key]['answered_pct']}%", f"{triage[key]['accuracy_when_answered_pct']}%")
              for label, key in (("Rules and model together (the tool)", "test"),
                                 ("Rules only", "test_rules_only"), ("Model only", "test_model_only"))]
    rules_better = (" Rules alone scored higher than the combined tool on this test."
                    if triage["test_rules_only"]["accuracy_when_answered_pct"]
                    > triage["test"]["accuracy_when_answered_pct"] else "")

    backlog = pd.read_csv(DOCS / "01_plan" / "jira_backlog.csv")
    types = Counter(backlog["Issue Type"])

    return "\n".join([
        markdown_table(["", "Goal", "Target", "Result"],
                       [("✅" if ok else "❌", goal, target, f"**{result}**") for ok, goal, target, result in goals]),
        "**Click any line below to open it.**",
        "",
        collapsed(
            "Data migration",
            f"{len(mocks)} rehearsals took rejected rows from {int(first.rejected_rows):,} to "
            f"{int(final.rejected_rows):,}",
            markdown_table(["Mock", "What changed", "Loaded", "Rejected", "Open findings", "Wrong fields",
                            "Field accuracy"], loads),
            "Control totals after the last mock: what the old system said, what was loaded, and the true figure.",
            "",
            markdown_table(["Control total", "Old system", "Loaded", "True"], totals),
            "The data steward is simulated. [Full mock load log](docs/02_migration/mock_load_log.md)"),
        collapsed(
            "Data quality",
            f"{detection['caught']} of {detection['injected']} planted errors caught by {len(RULES)} rules",
            markdown_table(["Area", "Before", "After", "Records still failing"], quality),
            f"Checked once, on current data: {once}.",
            "",
            f"False alarms: {detection['false_alarms']} (at most {detection['false_alarms_max']} across "
            f"{detection['seeds']} random damage sets).{misses} "
            "[Scorecard and inventory](docs/07_governance/data_inventory.md)"),
        collapsed(
            "What bad data would have cost", planning_headline,
            markdown_table(["Data used", "Items planned wrongly", "Over-ordered", "Under-ordered"], planning),
            f"{mrp['months_of_demand']} months of demand for {mrp['finished_products_with_demand']} products, against "
            f"{money(mrp['planned_value_true'])} planned from the true data. Items with no cost are not valued, so the "
            "money columns understate the error."),
        collapsed(
            "Demand forecast",
            f"error {abs(improvement):.0f}% {'below' if improvement > 0 else 'above'} the best simple method",
            markdown_table(["Method", "WRMSSE", "Shorter is better"], methods),
            f"28 days ahead, item by store. The method was chosen on {fc['validation_windows']} earlier windows, but "
            "the holdout was looked at more than once. [Full results](docs/05_predict/results.md)"),
        collapsed(
            "Price sensitivity", "usable by department, not by single item",
            markdown_table(["Department", "Elasticity", "95% interval"], departments),
            "An elasticity of -1 means a 1% price rise sells 1% fewer units. These come from observed prices, not price "
            f"experiments. Single items are not reliable: the two halves of history agree in sign "
            f"{elastic['stability_same_sign_pct']}% of the time."),
        collapsed(
            "Stock allocation", allocation_headline,
            markdown_table(["How stock is split across stores", "Revenue", "Units of sales lost",
                            "Of perfect foresight"], splits),
            "Supply equal to the forecast, scored against what actually sold."),
        collapsed(
            "EDI documents",
            f"{sum(edi['documents'].values()):,} written, {edi['caught']} of {edi['injected']} broken ones caught",
            markdown_table(["Set", "Document", "Written"], documents),
            f"Syntax errors in the generated documents: {edi['syntaxErrorsInGeneratedDocuments']}. Three-way match: "
            f"{edi['ordersMatched']} orders, {edi['ordersMatchedClean']} clean, {edi['matchExceptions']} exceptions "
            f"({exceptions}). [Three example orders](outputs/edi/); `make warehouse` writes them all."),
        collapsed(
            "Warehouse", f"the largest table has {biggest[1] / 1e6:.0f} million rows",
            markdown_table(["Where", "Result"], platforms)),
        collapsed(
            "Request sorter",
            f"right on {triage['test']['accuracy_when_answered_pct']}% of the requests it answered",
            markdown_table([f"Tested on {triage['test']['requests']} requests", "Answered", "Right"], sorter),
            f"One author wrote the rules and the test sentences, so expect less on real requests.{rules_better}"),
        collapsed(
            "Plan and backlog",
            f"{types['Epic']} epics, {types['Story']} stories, {backlog['Story Points'].sum():.0f} story points",
            "[Requirements](docs/01_plan/requirements.md) · [Process flows](docs/01_plan/process_flows.md) · "
            "[Mapping](docs/01_plan/source_to_target_mapping.md) · [Rules](docs/01_plan/data_quality_rules.md) · "
            "[Backlog](docs/01_plan/jira_backlog.csv)"),
    ]).rstrip()


def readme_headline(f: dict) -> str:
    """The results a reader sees first."""
    from .analysis import part_count_blind_test

    channels = f["channels"]
    margin = {name: 100 * float(row.margin) / float(row.revenue) for name, row in channels.iterrows()}
    blind = part_count_blind_test()
    alarms = blind["undamaged"] or "no"
    mocks, detection, fc, mrp = f["mocks"], f["detection"], f["forecast"], f["mrp"]
    final = mocks.loc[mocks.index.max()]
    improvement = 100 * (1 - fc["holdout_wrmsse"] / fc["best_baseline_wrmsse"])
    return markdown_table(["Question", "Answer"], [
        ("What would the bad data have cost?",
         f"In a planning simulation, **{money(mrp['legacy']['over_order_value'])}** of over-ordering on the old data, "
         f"{money(mrp['migrated']['over_order_value'])} after migration"),
        ("Can the migration be trusted?",
         f"**{int(mocks.unexplained_rows.sum())} rows** lost without a reason; {final.field_accuracy_pct}% of fields "
         f"right; {detection['caught']} of {detection['injected']} planted errors caught"),
        ("Can demand be forecast?",
         f"Error **{abs(improvement):.0f}% {'lower' if improvement > 0 else 'higher'}** than the best simple method, "
         f"on {HORIZON} days the model never saw (retail data)"),
        ("Where is money being lost?",
         f"Sales through resellers make **{margin['Reseller']:.1f}% margin**, against {margin['Online']:.1f}% online, "
         "over twelve months"),
        ("What did the data rules miss?",
         f"\"Extra zero\" part counts. A SQL check finds **{blind['found']} of {blind['planted']}** of them on "
         f"{blind['sets']} new sets of random errors, and flags {alarms} undamaged lines"),
    ])


def readme_analysis(f: dict) -> str:
    """One line per question asked in analysis/*.sql."""
    from . import analysis

    queries = analysis.queries()
    rows = []
    for name, result in f["analysis"].items():
        question = analysis.header(queries[name], "Title")
        rows.append((f"[{question}](docs/analysis.md#{analysis.anchor(question)})", analysis.FINDINGS[name](result),
                     f"[SQL](analysis/{name}.sql)"))
    return markdown_table(["Question", "Answer", "Query"], rows)


def with_block(page: str, markers: tuple[str, str], block: str) -> str:
    """Replace what sits between a pair of markers, and nothing else."""
    start, end = markers
    head, found_start, rest = page.partition(start)
    _, found_end, tail = rest.partition(end)
    if not (found_start and found_end):
        raise ValueError(f"README.md needs the {start} and {end} markers")
    return f"{head}{start}\n\n{block.strip()}\n\n{end}{tail}"


def readme(page: str, f: dict) -> str:
    for markers, block in ((HEADLINE, readme_headline), (ANALYSIS, readme_analysis), (RESULTS, readme_results)):
        page = with_block(page, markers, block(f))
    return page


def run() -> list[str]:
    f = facts()
    documents = {
        DOCS / "results.md": overview(f),
        DOCS / "02_migration" / "mock_load_log.md": mock_load_log(f),
        DOCS / "05_predict" / "results.md": prediction_results(f),
        ROOT / "notes" / "portfolio.md": portfolio(f),  # private: notes/ is not committed
        README: readme(README.read_text(), f),
    }
    for path, text in documents.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text.rstrip() + "\n")
    return [str(p.relative_to(ROOT)) for p in documents]


if __name__ == "__main__":
    print("\n".join(run()))
