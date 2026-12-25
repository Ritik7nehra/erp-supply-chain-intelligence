"""Export purchase orders from the warehouse for the EDI step.

Open orders become 850s. Orders received in the four weeks before cutover also
get the vendor's 856 and 810, so the three-way match has real receipts to check.
"""
from __future__ import annotations

import json

from .config import CUTOVER_DATE, OUTPUTS, WAREHOUSE_DB, connect

LOOKBACK_DAYS = 28


def export() -> dict[str, int]:
    con = connect(WAREHOUSE_DB, read_only=True)
    rows = con.execute(f"""
        SELECT l.purchase_order_id, l.po_line_id, l.status, l.order_date, l.ship_date, l.due_date,
               l.quantity, l.unit_price, l.received_qty, l.rejected_qty,
               m.legacy_item_number, m.description, m.base_uom,
               v.vendor_id, v.vendor_name, v.city, v.region, v.country,
               a.PSTLZ AS postal_code, a.STRAS AS street,
               e.EBELN IS NOT NULL AS is_open
        FROM mfg_marts.fct_purchase_order_line l
        JOIN mfg_marts.dim_material m USING (material_id)
        JOIN mfg_marts.dim_vendor v USING (vendor_id)
        JOIN raw_mfg.sap_lfa1 a ON a.LIFNR = l.vendor_id
        LEFT JOIN raw_mfg.sap_ekko e ON e.EBELN = lpad(CAST(l.purchase_order_id AS VARCHAR), 10, '0')
        WHERE e.EBELN IS NOT NULL
           OR (l.status = 4 AND l.ship_date > DATE '{CUTOVER_DATE}' - INTERVAL {LOOKBACK_DAYS} DAY
               AND l.ship_date <= DATE '{CUTOVER_DATE}')
        ORDER BY l.purchase_order_id, l.po_line_id
    """)
    names = [d[0] for d in rows.description]
    orders: dict[int, dict] = {}
    for values in rows.fetchall():
        r = dict(zip(names, values))
        order = orders.setdefault(r["purchase_order_id"], {
            "poNumber": str(r["purchase_order_id"]),
            "orderDate": r["order_date"].isoformat(),
            "shipDate": r["ship_date"].isoformat(),
            "isOpen": bool(r["is_open"]),
            "isReceived": r["status"] == 4,
            "vendor": {"id": r["vendor_id"].lstrip("0"), "name": r["vendor_name"], "street": r["street"] or "",
                       "city": r["city"], "region": r["region"] or "", "postalCode": r["postal_code"],
                       "country": r["country"]},
            "lines": [],
        })
        order["lines"].append({
            "line": len(order["lines"]) + 1,
            "item": r["legacy_item_number"],
            "description": r["description"],
            "uom": r["base_uom"],
            "quantity": int(r["quantity"]),
            "unitPrice": f"{r['unit_price']:.4f}",
            "dueDate": r["due_date"].isoformat(),
            "receivedQuantity": int(r["received_qty"]),
            "rejectedQuantity": int(r["rejected_qty"]),
        })
    con.close()

    folder = OUTPUTS / "edi"
    folder.mkdir(parents=True, exist_ok=True)
    payload = {"buyer": {"id": "1000", "name": "Adventure Works Cycles"}, "orders": list(orders.values())}
    (folder / "purchase_orders.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")
    return {"orders": len(orders), "open": sum(o["isOpen"] for o in orders.values()),
            "received": sum(o["isReceived"] for o in orders.values())}


if __name__ == "__main__":
    print(export())
