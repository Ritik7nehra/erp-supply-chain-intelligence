"""Run the questions in analysis/*.sql and write docs/analysis.md.

    python -m pipeline.analysis

Each query file says what it asks in its first comment lines. The sentence above
each table is worked out from the rows the query returned, so it cannot drift
from them. Columns starting with an underscore feed that sentence and are not shown.
"""
from __future__ import annotations

from collections import Counter
from functools import cache

import duckdb
import pandas as pd

from .config import DOCS, LEGACY_DB, OUTPUTS, ROOT, SEED, THREADS, WAREHOUSE_DB, connect
from .dq_rules import RULES
from .inject import inject
from .report_docs import markdown_table, money

QUERIES = ROOT / "analysis"
TARGET = DOCS / "analysis.md"
MONEY = {"revenue", "margin", "spend", "three_month_average_revenue"}


BLIND_SETS = 30


def header(sql: str, key: str) -> str:
    """The text of a `-- Key:` comment line, or nothing."""
    for line in sql.splitlines():
        if line.startswith(f"-- {key}:"):
            return line.split(":", 1)[1].strip()
    return ""


def queries() -> dict[str, str]:
    return {path.stem: path.read_text() for path in sorted(QUERIES.glob("*.sql"))}


def run_all(con) -> dict[str, pd.DataFrame]:
    return {name: con.execute(sql).df() for name, sql in queries().items()}


def part_count_score(flagged: pd.DataFrame) -> dict:
    """How the part-count check compares with the list of planted errors. Only this score reads that list."""
    ledger = pd.read_csv(OUTPUTS / "error_ledger.csv")
    planted = ledger[ledger.error_type == "bom_quantity_extra_zero"]
    con = connect(LEGACY_DB, read_only=True)
    lines = con.execute("""
        SELECT b.bom_line_id, p.name AS assembly, c.name AS part FROM erp.bom b
        JOIN aw."Product" p ON p.ProductID = b.parent_item_id
        JOIN aw."Product" c ON c.ProductID = b.component_item_id
        WHERE b.valid_from <= DATE '2025-07-01' AND (b.valid_to IS NULL OR b.valid_to >= DATE '2025-07-01')""").df()
    con.close()
    wrong = lines[lines.bom_line_id.isin(planted.record_key.astype(int))]
    hits = flagged.merge(wrong, on=["assembly", "part"])
    by_type = pd.read_csv(OUTPUTS / "detection_by_type.csv").set_index("error_type")
    return {"flagged": len(flagged), "planted_in_force": len(wrong), "found": len(hits),
            "caught_by_rules": int(by_type.loc["bom_quantity_extra_zero", "caught"])}


@cache
def part_count_blind_test(sets: int = BLIND_SETS) -> dict:
    """The part-count query, unchanged, on new random damage that played no part in writing it."""
    sql = queries()["07_part_counts_to_check"]
    total = Counter(planted=0, found=0, flagged=0, undamaged=0)
    for seed in range(SEED + 1, SEED + 1 + sets):
        con = duckdb.connect()
        con.execute(f"SET threads={THREADS}")
        con.execute(f"ATTACH '{LEGACY_DB}' AS source (READ_ONLY)")
        ledger = inject(con, src="source.erp", dst="dirty", seed=seed)
        # The query reads two warehouse tables. Give it the damaged legacy data under their names.
        con.execute("CREATE SCHEMA mfg_staging")
        con.execute("CREATE SCHEMA mfg_marts")
        con.execute("""
            CREATE VIEW mfg_staging.stg_bom_item AS
            SELECT parent_item_id AS parent_material_id, component_item_id AS component_material_id,
                   qty AS quantity_per, valid_from, coalesce(valid_to, DATE '9999-12-31') AS valid_to
            FROM dirty.bom""")
        con.execute("""
            CREATE VIEW mfg_marts.dim_material AS
            SELECT item AS material_id, CAST(item AS VARCHAR) AS description
            FROM (SELECT parent_item_id AS item FROM dirty.bom UNION SELECT component_item_id FROM dirty.bom)""")
        rows = con.execute(sql).df()
        lines = con.execute("""
            SELECT bom_line_id, CAST(parent_item_id AS VARCHAR) AS assembly, CAST(component_item_id AS VARCHAR) AS part,
                   CAST(qty AS INTEGER) AS count_in_this_assembly
            FROM dirty.bom
            WHERE valid_from <= DATE '2025-07-01' AND (valid_to IS NULL OR valid_to >= DATE '2025-07-01')""").df()
        con.close()
        flagged = set(lines.merge(rows, on=["assembly", "part", "count_in_this_assembly"]).bom_line_id.astype(str))
        damaged = ledger[ledger.table_name == "bom"]
        planted = set(damaged[damaged.error_type == "bom_quantity_extra_zero"].record_key.astype(str))
        planted &= set(lines.bom_line_id.astype(str))
        total.update(planted=len(planted), found=len(flagged & planted), flagged=len(flagged),
                     undamaged=len(flagged - set(damaged.record_key.astype(str))))
    return {"sets": sets, **total}


def abc(rows: pd.DataFrame) -> str:
    top = rows.iloc[0]
    return (f"{int(top.products)} of {int(rows.products.sum())} products bring {top.revenue_pct:.0f}% of revenue, and "
            f"{int(top.steady_x)} of those sell steadily: the natural ones to replenish automatically.")


def trend(rows: pd.DataFrame) -> str:
    total, before = rows.revenue.sum(), rows._revenue_year_before.iloc[0]
    return (f"Revenue over the twelve months was {money(total)}, {100 * (total / before - 1):.0f}% up on the twelve "
            f"before, but single months move by {rows.on_month_pct.min():+.0f}% to {rows.on_month_pct.max():+.0f}%.")


def discounts(rows: pd.DataFrame) -> str:
    plain, rest = rows.iloc[0], rows.iloc[1:]
    losing = int((rest.margin < 0).sum())
    bands = "every discount band loses money" if losing == len(rest) else f"{losing} of {len(rest)} discount bands lose money"
    cause = " The price itself is the problem, and discounts make it worse." if plain.margin_pct < 10 else ""
    return f"Without any discount, reseller sales make {plain.margin_pct:.1f}% margin, and {bands}.{cause}"


def vendors(rows: pd.DataFrame) -> str:
    first = rows.iloc[0]
    return (f"{int(first._vendors_for_half)} of {int(first._vendors)} vendors take half of all purchase spend. The largest, "
            f"{first.vendor}, takes {first.share_pct:.1f}% and had {first.rejected_pct:.2f}% of its goods rejected.")


def stock(rows: pd.DataFrame) -> str:
    first = rows.iloc[0]
    low = (f", and {int(first._healthy)} are still marked Healthy, so their reorder points are too low"
           if first._healthy else "")
    return (f"{int(first._products)} products would run out before new stock could arrive. "
            f"{int(first._empty)} have none left{low}.")


def segments(rows: pd.DataFrame) -> str:
    risk = rows.set_index("segment").loc["At risk: used to order often"]
    return (f"{int(risk.customers)} store customers who used to order often have stopped (half of them more than "
            f"{int(risk.median_days_since_last_order)} days ago). They brought {risk.revenue_pct:.1f}% of store revenue.")


def part_counts(rows: pd.DataFrame) -> str:
    score = part_count_score(rows)
    caught = score["caught_by_rules"]
    rules = f"none of the {len(RULES)} rules caught" if caught == 0 else f"the {len(RULES)} rules caught only {caught} of"
    found, flagged, planted = score["found"], score["flagged"], score["planted_in_force"]
    lines = f"All {flagged} lines flagged are" if found == flagged else f"{found} of the {flagged} lines flagged are"
    share = "every one" if found == planted else f"{found} of the {planted}"
    blind = part_count_blind_test()
    alarms = blind["undamaged"] or "no"
    return (f"{lines} planted \"extra zero\" errors, which {rules}. They are {share} of those errors on part lists "
            f"in use. On {blind['sets']} new sets of random errors it found {blind['found']} of {blind['planted']}, and "
            f"flagged {alarms} undamaged lines.")


FINDINGS = {
    "01_abc_xyz_products": abc,
    "02_sales_trend": trend,
    "03_reseller_discounts": discounts,
    "04_vendor_concentration": vendors,
    "05_stock_that_runs_out": stock,
    "06_store_customer_segments": segments,
    "07_part_counts_to_check": part_counts,
}


def shown(column: str, value) -> str:
    if pd.isna(value):
        return ""
    if column in MONEY:
        return money(float(value))
    if column.endswith("_pct"):
        return f"{value:g}%"
    if isinstance(value, str):
        return value
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,}"


def title(column: str) -> str:
    if column[-2:] in ("_x", "_y", "_z"):  # the XYZ classes keep their letter
        return f"{title(column[:-2])} ({column[-1].upper()})"
    return column.replace("_pct", " %").replace("_", " ").capitalize()


def document(results: dict[str, pd.DataFrame]) -> str:
    sqls = queries()
    lines = ["# SQL analysis", "",
             f"{len(results)} business questions answered in SQL on the warehouse. Generated by "
             "`python -m pipeline.analysis`; change the query files in [`analysis/`](../analysis/), not this page.", "",
             "> Public sample data, with errors planted on purpose. Read these as worked examples, not advice.", ""]
    lines += [f"{i}. [{header(sqls[name], 'Title')}](#{anchor(header(sqls[name], 'Title'))})"
              for i, name in enumerate(results, 1)]
    for name, rows in results.items():
        visible = [c for c in rows.columns if not c.startswith("_")]
        table = markdown_table([title(c) for c in visible],
                               [[shown(c, row[c]) for c in visible] for _, row in rows.iterrows()])
        note = header(sqls[name], "Note")
        lines += ["", f"## {header(sqls[name], 'Title')}", "", f"**{FINDINGS[name](rows)}**", "", table.rstrip(), "",
                  f"Query: [`{name}.sql`](../analysis/{name}.sql). Shows: {header(sqls[name], 'Skills')}."
                  + (f" {note}" if note else "")]
    return "\n".join(lines) + "\n"


def anchor(heading: str) -> str:
    """The link GitHub gives a heading."""
    kept = "".join(c for c in heading.lower() if c.isalnum() or c in " -_")
    return kept.replace(" ", "-")


def run() -> dict:
    con = connect(WAREHOUSE_DB, read_only=True)
    results = run_all(con)
    con.close()
    TARGET.write_text(document(results))
    return {"file": str(TARGET.relative_to(ROOT)), "questions": len(results)}


if __name__ == "__main__":
    print(run())
