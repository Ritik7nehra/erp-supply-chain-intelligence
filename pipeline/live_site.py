"""Build the live site: several static pages in web/site, with no server.

    python -m pipeline.live_site

Figures come from the warehouse or from result files written by earlier steps.
The dashboard and the request sorter are the pages those steps already build,
given the site's top bar. The other pages are made here from web/src.

Sales of single Walmart items are not published, apart from the one worked
example the pipeline already writes: the forecast page shows store and
department totals.
"""
from __future__ import annotations

import html
import json
import shutil
from collections import Counter

import pandas as pd

from .config import DOCS, OUTPUTS, ROOT, WAREHOUSE_DB, connect
from .dq_rules import RULES
from .m5data import HORIZON, TRAIN_DAYS

SOURCES = ROOT / "web" / "src"
SITE = ROOT / "web" / "site"
ASSETS = SITE / "assets"
REPOSITORY = "https://github.com/Ritik7nehra/erp-supply-chain-intelligence"
HISTORY = 90  # training days drawn before the unseen ones

# page: (folder, title, sentence under the title)
PAGES = {
    "home": ("", "ERP migration and supply chain intelligence",
             "A manufacturer is replacing its ERP and its data is bad. This project cleans and moves it, "
             "builds a warehouse, trades documents with suppliers, forecasts demand and reports on it all."),
    "quality": ("quality", "Data quality lab",
                "Watch three trial loads, guess which planted errors the rules catch, and browse every error."),
    "edi": ("edi", "EDI lab",
            "Open a real purchase order's documents, damage them, and watch the project's own checks react."),
    "forecast": ("forecast", "Demand and pricing",
                 "Compare the forecast with what sold on days it never saw, and try a price change."),
    "stock": ("stock", "Stock planner",
              "Split scarce stock across ten stores yourself, then see what bad master data does to purchasing."),
    "project": ("project", "Project",
                "The backlog, the field mapping, the data inventory, and what to check before quoting a number."),
}


def read_json(path):
    value = json.loads(path.read_text())
    return value[0] if isinstance(value, list) else value


def records(frame: pd.DataFrame) -> list[dict]:
    return json.loads(frame.to_json(orient="records"))


def csv(*parts) -> list[dict]:
    return records(pd.read_csv(OUTPUTS.joinpath(*parts)))


def script_data(value) -> str:
    text = json.dumps(value, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    return f"window.DATA = {text};\n"


# ---------- page data ----------

def home() -> dict:
    mocks = pd.read_csv(OUTPUTS / "migration" / "mock_summary.csv").set_index("mock")
    last = mocks.iloc[-1]
    detection = read_json(OUTPUTS / "detection_summary.json")
    forecast = read_json(OUTPUTS / "forecast" / "summary.json")
    edi = read_json(OUTPUTS / "edi" / "summary.json")
    mrp = read_json(OUTPUTS / "mrp" / "summary.json")
    triage = read_json(OUTPUTS / "triage" / "metrics.json")["test"]
    backlog = pd.read_csv(DOCS / "01_plan" / "jira_backlog.csv")
    return {
        "goals": [
            {"label": "Rows lost without a reason", "value": f"{int(last.unexplained_rows):,}",
             "target": "target 0", "met": bool(last.unexplained_rows == 0)},
            {"label": "Planted errors caught", "value": f"{detection['detection_pct']}%",
             "target": "target at least 80%", "met": detection["detection_pct"] >= 80},
            {"label": "Field accuracy, last trial load", "value": f"{last.field_accuracy_pct}%",
             "target": "target at least 99.9%", "met": bool(last.field_accuracy_pct >= 99.9)},
            {"label": "Forecast error (WRMSSE)", "value": f"{forecast['holdout_wrmsse']:.3f}",
             "target": f"target below {forecast['seasonal_naive_wrmsse']}, lower is better",
             "met": forecast["holdout_wrmsse"] < forecast["seasonal_naive_wrmsse"]},
        ],
        "cards": {
            "dashboard": "Seven views with filters and a world map",
            "quality": f"{detection['caught']} of {detection['injected']} planted errors caught",
            "edi": f"{sum(edi['documents'].values()):,} documents, {edi['ordersMatched']} orders matched",
            "forecast": f"WRMSSE {forecast['holdout_wrmsse']:.3f} on {HORIZON} unseen days",
            "stock": f"Over-ordering cut from ${mrp['legacy']['over_order_value']:,.0f} "
                     f"to ${mrp['migrated']['over_order_value']:,.0f}",
            "sorter": f"Right on {triage['accuracy_when_answered_pct']}% of the test requests it answered",
            "project": f"{(backlog['Issue Type'] == 'Story').sum()} stories in "
                       f"{(backlog['Issue Type'] == 'Epic').sum()} epics",
        },
    }


def quality() -> dict:
    migration = OUTPUTS / "migration"
    scorecard = pd.read_csv(migration / "scorecard.csv")
    failed = {(r.rule_id, r.mock): int(r.failed) for r in scorecard.itertuples()}
    mocks = pd.read_csv(migration / "mock_summary.csv")
    rejects = pd.read_csv(migration / "rejects.csv")
    reasons = {}
    for mock in mocks["mock"]:
        count = Counter(part.strip() for text in rejects.loc[rejects["mock"] == mock, "reason"]
                        for part in text.split(";"))
        reasons[int(mock)] = [[reason, n] for reason, n in count.most_common()]
    detail = pd.read_csv(OUTPUTS / "detection_detail.csv", dtype=str, keep_default_na=False)
    return {
        "rules": [{"id": r.id, "table": r.table, "name": r.name, "dimension": r.dimension,
                   "severity": r.severity, "failed": [failed.get((r.id, int(m))) for m in mocks["mock"]]}
                  for r in sorted(RULES, key=lambda r: r.id)],
        "mocks": records(mocks),
        "control": csv("migration", "control.csv"),
        "rejects": reasons,
        "errors": [{"id": r.error_id, "type": r.error_type, "table": r.table_name, "record": r.record_key,
                    "field": r.field, "before": r.original_value, "after": r.injected_value,
                    "expected": r.expected, "rules": [x for x in r.caught_by.split(",") if x],
                    "caught": r.caught == "True"} for r in detail.itertuples()],
    }


def edi() -> dict:
    summary = read_json(OUTPUTS / "edi" / "summary.json")
    return {"input": read_json(OUTPUTS / "edi" / "purchase_orders.json"), "summary": summary}


def forecast() -> dict:
    con = connect(WAREHOUSE_DB, read_only=True)
    actual = con.execute("""
        SELECT f.store_id AS store, i.dept_id AS dept, f.day_index AS day, sum(f.units) AS units
        FROM retail_marts.fct_daily_sales f JOIN retail_marts.dim_item i USING (item_id)
        WHERE f.day_index > ? GROUP BY ALL ORDER BY ALL""", [TRAIN_DAYS - HISTORY]).df()
    dates = [str(row[0])[:10] for row in con.execute(
        "SELECT date FROM retail_marts.dim_calendar WHERE day_index > ? AND day_index <= ? ORDER BY day_index",
        [TRAIN_DAYS - HISTORY, TRAIN_DAYS + HORIZON]).fetchall()]
    items = con.execute("SELECT item_id, dept_id FROM retail_marts.dim_item").df()
    # The last four weeks that lie wholly inside the training days.
    base = con.execute("""
        WITH last AS (SELECT date AS day FROM retail_marts.dim_calendar WHERE day_index = ?)
        SELECT i.dept_id AS dept, sum(w.units) AS units, sum(w.units * w.sell_price) AS revenue,
               count(DISTINCT w.wm_yr_wk) AS weeks
        FROM retail_marts.fct_weekly_sales_price w JOIN retail_marts.dim_item i USING (item_id), last
        WHERE w.week_start + INTERVAL 6 DAY <= last.day AND w.week_start > last.day - INTERVAL 34 DAY
        GROUP BY 1 ORDER BY 1""", [TRAIN_DAYS]).df()
    con.close()

    ahead = [f"d_{TRAIN_DAYS + h}" for h in range(1, HORIZON + 1)]
    predicted = pd.read_parquet(OUTPUTS / "forecast" / "forecast_holdout.parquet")
    predicted = predicted.merge(items, on="item_id", validate="many_to_one")
    predicted = predicted.groupby(["store_id", "dept_id"])[ahead].sum()

    series = []
    for (store, dept), rows in actual.groupby(["store", "dept"], sort=True):
        if len(rows) != HISTORY + HORIZON or (store, dept) not in predicted.index:
            raise ValueError(f"Incomplete series for {store} {dept}")
        series.append({"store": store, "dept": dept,
                       "actual": [int(v) for v in rows.sort_values("day").units],
                       "forecast": [round(float(v), 1) for v in predicted.loc[(store, dept)]]})

    pooled = pd.read_csv(OUTPUTS / "elasticity" / "department_pooled.csv")
    pooled = pooled[(pooled["sample"] == "all listed weeks") & (pooled["period"] == "all")].set_index("dept_id")
    prices = [{"dept": r.dept, "units": round(float(r.units / r.weeks)), "price": round(float(r.revenue / r.units), 2),
               "elasticity": round(float(pooled.elasticity[r.dept]), 3),
               "low": round(float(pooled.ci_low[r.dept]), 3), "high": round(float(pooled.ci_high[r.dept]), 3)}
              for r in base.itertuples()]
    return {"dates": dates, "history": HISTORY, "series": series, "prices": prices}


def stock() -> dict:
    folder = OUTPUTS / "allocation"
    example = pd.read_csv(folder / "example.csv")
    item = read_json(folder / "example.json")["item_id"]
    week = [f"d_{TRAIN_DAYS + h}" for h in range(1, 8)]
    predicted = pd.read_parquet(OUTPUTS / "forecast" / "forecast_holdout.parquet",
                                filters=[("item_id", "==", item)]).set_index("store_id")
    alpha = pd.read_csv(OUTPUTS / "forecast" / "dispersion.csv").set_index("group").alpha
    dept = item.rsplit("_", 1)[0]
    return {
        "example": {"item": item, "stores": [
            {"store": r.store, "mean": round(float(predicted.loc[r.store, week].astype("float64").sum()), 6),
             "alpha": float(alpha[f"{r.store}|{dept}"]), "price": float(r.price), "sold": int(r.actually_sold),
             "planned": {"forecast": int(r.by_forecast), "optimised": int(r.optimised)}}
            for r in example.itertuples()]},
        "scenarios": csv("allocation", "comparison.csv"),
        "plan": csv("mrp", "material_plan.csv"),
        "mrp": read_json(OUTPUTS / "mrp" / "summary.json"),
    }


def project() -> dict:
    backlog = pd.read_csv(DOCS / "01_plan" / "jira_backlog.csv")
    mapping = pd.read_csv(DOCS / "01_plan" / "source_to_target_mapping.csv", dtype=str, keep_default_na=False)
    inventory = pd.read_csv(OUTPUTS / "governance" / "data_inventory.csv", keep_default_na=False)
    return {
        "repository": REPOSITORY,
        "backlog": [{"id": int(r["Issue Id"]), "parent": None if pd.isna(r["Parent"]) else int(r["Parent"]),
                     "type": r["Issue Type"], "summary": r["Summary"], "description": r["Description"],
                     "priority": r["Priority"],
                     "points": None if pd.isna(r["Story Points"]) else int(r["Story Points"])}
                    for r in backlog.to_dict("records")],
        "mapping": records(mapping),
        "inventory": records(inventory[["asset", "layer", "domain", "owner", "classification",
                                        "personal_data", "rows", "refresh", "retention"]]),
    }


DATA = {"home": home, "quality": quality, "edi": edi, "forecast": forecast, "stock": stock, "project": project}


# ---------- files ----------

def edi_library() -> str:
    """The project's EDI code, unchanged, wrapped so a browser can load it."""
    sources = {name: (ROOT / "edi" / "lib" / f"{name}.js").read_text()
               for name in ("money", "x12", "validate", "documents", "match", "inject")}
    sources["run"] = (ROOT / "edi" / "run.js").read_text()
    parts = [
        "/* Generated from edi/ by pipeline/live_site.py. Do not edit. */",
        "window.EDI = (() => {",
        "const modules = {};",
        "const loaded = {};",
        "// Only run.js asks for Node's files and paths, and only its command line part uses them.",
        "const stubs = { 'node:fs': {}, 'node:path': { join: () => '' } };",
        "function require(name) {",
        "  if (stubs[name]) return stubs[name];",
        "  const key = name.split('/').pop();",
        "  if (!loaded[key]) {",
        "    const module = { exports: {} };",
        "    loaded[key] = module;",
        "    modules[key](module, module.exports, require, '');",
        "  }",
        "  return loaded[key].exports;",
        "}",
    ]
    for name, source in sources.items():
        parts.append(f"modules['{name}'] = function (module, exports, require, __dirname) {{\n{source}}};")
    parts.append("return { ...require('run'), ...require('validate'), ...require('inject'), "
                 "...require('match') };")
    parts.append("})();")
    return "\n".join(parts) + "\n"


def page(key: str) -> str:
    folder, title, lead = PAGES[key]
    up = "../" if folder else ""
    heading = title if key == "home" else f"{title} · Supply chain intelligence"
    extra = {"edi": ["edi-lib.js"], "stock": ["alloc.js"]}.get(key, [])
    scripts = "\n".join(f'<script src="{up}assets/{name}"></script>'
                        for name in ["charts.js", "common.js", *extra, f"data-{key}.js", f"{key}.js"])
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(heading)}</title>
<meta name="description" content="{html.escape(lead)}">
<link rel="stylesheet" href="{up}assets/site.css">
<link rel="stylesheet" href="{up}assets/bar.css">
</head>
<body data-page="{key}" data-root="{up}">
<script src="{up}assets/bar.js"></script>
<main class="page">
<header class="page-head">
<h1>{html.escape(title)}</h1>
<p class="lead">{html.escape(lead)}</p>
</header>
<div id="view"></div>
</main>
<div id="tooltip" role="status" hidden></div>
{scripts}
</body>
</html>
"""


def with_bar(source: str, key: str) -> str:
    """Give a finished page from an earlier step the site's top bar."""
    for marker in ("</head>", "<body>"):
        if source.count(marker) != 1:
            raise ValueError(f"Expected one {marker} in the {key} page")
    return (source
            .replace("</head>", '<link rel="stylesheet" href="../assets/bar.css">\n</head>')
            .replace("<body>", f'<body data-page="{key}" data-root="../">\n<script src="../assets/bar.js"></script>'))


def write(path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def build() -> dict:
    """Make every file first and then replace the folder, so a failed build leaves the last site as it was."""
    charts = ROOT / "dashboards" / "src"
    pages = {f"assets/{source.name}": source.read_text() for source in SOURCES.glob("*.js")}
    pages["assets/charts.js"] = (charts / "charts.js").read_text()
    pages["assets/site.css"] = (charts / "style.css").read_text() + (SOURCES / "site.css").read_text()
    pages["assets/bar.css"] = (SOURCES / "bar.css").read_text()
    pages["assets/edi-lib.js"] = edi_library()
    for key, data in DATA.items():
        pages[f"assets/data-{key}.js"] = script_data(data())
        pages[f"{PAGES[key][0]}/index.html".lstrip("/")] = page(key)
    dashboard = (ROOT / "dashboards" / "supply_chain_dashboard.html").read_text()
    pages["dashboard/index.html"] = with_bar(dashboard, "dashboard")
    sorter = (ROOT / "triage" / "web" / "index.html").read_text()
    pages["sorter/index.html"] = with_bar(sorter, "sorter")

    shutil.rmtree(SITE, ignore_errors=True)
    for name, text in pages.items():
        write(SITE / name, text)
    files = [p for p in SITE.rglob("*") if p.is_file()]
    return {"folder": str(SITE.relative_to(ROOT)), "files": len(files),
            "bytes": sum(p.stat().st_size for p in files)}


if __name__ == "__main__":
    print(build())
