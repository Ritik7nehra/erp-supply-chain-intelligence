"""What bad data would cost: the same material plan run on three data sets.

Demand is identical in all three: average monthly unit sales of finished
products over the last six full months. Only the bill of materials, stock and
safety stock differ:

* true      the undamaged data
* legacy    the old system as it is, errors included
* migrated  after mock load 3

A standard level-by-level MRP nets each item against its stock before passing
the shortfall down to its components. BOM lines that form a loop are left out,
as an ERP refuses to explode a recursive BOM, so loops show up as missing
requirements rather than as runaway quantities.

Money values cover only items with a cost in their own unit of measure. A vendor
price per can or carton is not applied to a quantity in ounces or pieces.
"""
from __future__ import annotations

import json
from collections import defaultdict

import pandas as pd

from .config import CUTOVER_DATE, LEGACY_DB, OUTPUTS, TARGET_DB, connect
from .dq import cycle_edges

FOLDER = OUTPUTS / "mrp"
MONTHS = 6


def plan(demand: dict[int, float], bom: list[tuple[int, int, float]], stock: dict[int, float],
         safety: dict[int, float]) -> tuple[dict[int, float], int]:
    """Planned quantity per item, and how many BOM lines were skipped as loops.

    ``bom`` is (parent, component, quantity per). Items are processed only after
    all of their parents, so each is netted once against total requirements.
    """
    looped = set(cycle_edges([(i, p, c) for i, (p, c, _) in enumerate(bom)]))
    children: dict[int, list[tuple[int, float]]] = defaultdict(list)
    waiting: dict[int, int] = defaultdict(int)
    items = set(demand) | set(stock) | set(safety)
    for number, (parent, component, qty) in enumerate(bom):
        items.update((parent, component))
        if number not in looped:
            children[parent].append((component, qty))
            waiting[component] += 1

    gross: dict[int, float] = defaultdict(float)
    for item, qty in demand.items():
        gross[item] += qty
    ready = sorted(i for i in items if waiting[i] == 0)
    planned: dict[int, float] = {}
    while ready:
        item = ready.pop()
        need = max(0.0, gross[item] + safety.get(item, 0) - stock.get(item, 0)) if gross[item] > 0 else 0.0
        planned[item] = need
        for component, qty in children[item]:
            gross[component] += need * max(qty, 0.0)
            waiting[component] -= 1
            if waiting[component] == 0:
                ready.append(component)
    if len(planned) != len(items):
        raise AssertionError("loop lines were not fully removed")
    return planned, len(looped)


def _inputs(con, schema: str) -> tuple[list, dict, dict]:
    bom = [(p, c, float(q or 0)) for p, c, q in con.execute(
        f"SELECT parent_item_id, component_item_id, qty FROM {schema}.bom "
        f"WHERE parent_item_id IS NOT NULL AND component_item_id IS NOT NULL "
        f"AND valid_from <= DATE '{CUTOVER_DATE}' AND (valid_to IS NULL OR valid_to >= DATE '{CUTOVER_DATE}') "
        f"ORDER BY bom_line_id").fetchall()]
    stock = {i: float(q) for i, q in con.execute(
        f"SELECT item_id, sum(qty_on_hand) FROM {schema}.inventory GROUP BY 1").fetchall()}
    safety = {i: float(q) for i, q in con.execute(
        f"SELECT item_id, max(safety_stock) FROM {schema}.item_master GROUP BY 1").fetchall()}
    return bom, stock, safety


def run() -> dict:
    con = connect(TARGET_DB, read_only=True)
    con.execute(f"ATTACH '{LEGACY_DB}' AS src (READ_ONLY)")
    end = f"date_trunc('month', DATE '{CUTOVER_DATE}')"
    demand = {i: float(q) / MONTHS for i, q in con.execute(f"""
        SELECT l.item_id, sum(l.qty) FROM src.erp.so_line l JOIN src.erp.so_header h USING (so_id)
        JOIN src.erp.item_master m USING (item_id)
        WHERE h.order_date >= {end} - INTERVAL {MONTHS} MONTH AND h.order_date < {end} AND m.is_sellable
        GROUP BY 1""").fetchall()}
    cost = {i: float(c) for i, c in con.execute(
        "SELECT item_id, std_cost FROM src.erp.item_master WHERE std_cost > 0").fetchall()}
    # Parts with no standard cost are priced from the vendor record, only when
    # the vendor quotes in the same unit the part is used in.
    for item, price in con.execute(
            "SELECT r.item_id, min(r.std_price) FROM src.erp.info_record r JOIN src.erp.item_master i "
            "ON i.item_id = r.item_id AND i.base_uom = r.order_uom GROUP BY 1").fetchall():
        cost.setdefault(item, float(price))
    names = dict(con.execute("SELECT item_id, item_no || ' ' || description FROM src.erp.item_master").fetchall())

    plans, loops = {}, {}
    for label, schema in (("true", "src.erp"), ("legacy", "src.dirty"), ("migrated", "stage3")):
        bom, stock, safety = _inputs(con, schema)
        plans[label], loops[label] = plan(demand, bom, stock, safety)
    con.close()

    items = sorted(set().union(*plans.values()))
    frame = pd.DataFrame({"item_id": items})
    frame["material"] = frame.item_id.map(names).fillna("unknown item (bad reference)")
    frame["unit_cost"] = frame.item_id.map(cost).fillna(0.0)
    for label, values in plans.items():
        frame[f"planned_{label}"] = frame.item_id.map(values).fillna(0.0).round(2)

    summary = {"months_of_demand": MONTHS, "finished_products_with_demand": len(demand)}
    for label in ("legacy", "migrated"):
        gap = frame[f"planned_{label}"] - frame.planned_true
        summary[label] = {
            "items_planned_wrong": int((gap.abs() > 0.5).sum()),
            "over_order_value": round(float((gap.clip(lower=0) * frame.unit_cost).sum()), 0),
            "under_order_value": round(float(((-gap).clip(lower=0) * frame.unit_cost).sum()), 0),
            "items_wrong_with_no_cost": int(((gap.abs() > 0.5) & (frame.unit_cost == 0)).sum()),
            "bom_lines_skipped_as_loops": loops[label],
        }
        frame[f"value_gap_{label}"] = (gap * frame.unit_cost).round(2)
    summary["planned_value_true"] = round(float((frame.planned_true * frame.unit_cost).sum()), 0)

    FOLDER.mkdir(parents=True, exist_ok=True)
    frame.sort_values("value_gap_legacy", key=lambda s: s.abs(), ascending=False).to_csv(
        FOLDER / "material_plan.csv", index=False)
    (FOLDER / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
