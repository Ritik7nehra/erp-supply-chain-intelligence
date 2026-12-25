"""Damage a copy of the legacy extract on purpose and write down every change.

The ledger is the answer key. It is read only by the scoring step, never by the
data quality rules or the migration.

Some error types are deliberately hard or impossible to detect with rules (a
plausible but wrong quantity, a renamed duplicate) so that the measured
detection rate says something about the limits of the checks.
"""
from __future__ import annotations

import random

import pandas as pd

from .config import CUTOVER_DATE, LEGACY_DB, OUTPUTS, SEED, connect
from .legacy import KEYS
from .dq import record_key

LEDGER_COLUMNS = ["error_id", "error_type", "table_name", "record_key", "field",
                  "original_value", "injected_value", "expected"]

OPEN_PO = (f"order_date <= DATE '{CUTOVER_DATE}' AND status <> 3 "
           f"AND (ship_date > DATE '{CUTOVER_DATE}' OR status IN (1, 2))")
OPEN_SO = f"order_date <= DATE '{CUTOVER_DATE}' AND ship_date > DATE '{CUTOVER_DATE}'"


ABBREVIATIONS = [("Mountain", "Mtn"), ("Road", "Rd"), ("Frame", "Frm"), ("Touring", "Trg"),
                 ("Black", "Blk"), ("Silver", "Slv"), ("Assembly", "Assy"), ("Front", "Frt"),
                 ("Washer", "Wshr"), ("Crankarm", "Crnk"), ("Handlebar", "Hndlbr")]


class Injector:
    def __init__(self, con, src: str, dst: str, seed: int):
        self.con, self.src, self.dst = con, src, dst
        self.rng = random.Random(seed)
        self.ledger: list[tuple] = []
        self.used: set[tuple[str, str]] = set()
        self._next_id = 900000
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {dst}")
        for table in KEYS:
            con.execute(f"CREATE OR REPLACE TABLE {dst}.{table} AS SELECT * FROM {src}.{table}")

    # -- helpers -----------------------------------------------------------
    def new_id(self) -> int:
        self._next_id += 1
        return self._next_id

    def rows(self, table: str, where: str = "true") -> list[dict]:
        order = ", ".join(KEYS[table])
        result = self.con.execute(f"SELECT * FROM {self.dst}.{table} WHERE {where} ORDER BY {order}")
        names = [d[0] for d in result.description]
        return [dict(zip(names, r)) for r in result.fetchall()]

    def pick(self, table: str, n: int, where: str = "true") -> list[dict]:
        """``n`` rows that no earlier error has touched."""
        keys = KEYS[table]
        free = [r for r in self.rows(table, where)
                if (table, record_key([r[k] for k in keys])) not in self.used]
        chosen = self.rng.sample(free, min(n, len(free)))
        for r in chosen:
            self.used.add((table, record_key([r[k] for k in keys])))
        return chosen

    def log(self, error_type, table, key, field, original, injected, expected="detectable"):
        self.ledger.append((f"E{len(self.ledger) + 1:04d}", error_type, table, record_key(key), field,
                            None if original is None else str(original),
                            None if injected is None else str(injected), expected))

    def set_value(self, table: str, row: dict, field: str, value) -> None:
        where = " AND ".join(f"{k} = ?" for k in KEYS[table])
        self.con.execute(f"UPDATE {self.dst}.{table} SET {field} = ? WHERE {where}",
                         [value] + [row[k] for k in KEYS[table]])

    def insert(self, table: str, row: dict) -> None:
        cols = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        self.con.execute(f"INSERT INTO {self.dst}.{table} ({cols}) VALUES ({marks})", list(row.values()))

    def mutate(self, error_type, table, n, field, fn, where="true", expected="detectable"):
        for row in self.pick(table, n, where):
            original = row[field]
            value = fn(row)
            self.set_value(table, row, field, value)
            key_row = {**row, field: value}
            self.log(error_type, table, [key_row[k] for k in KEYS[table]], field, original, value, expected)

    # -- material master ---------------------------------------------------
    def _duplicate_item(self, error_type, n, change, expected="detectable"):
        for row in self.pick("item_master", n, "std_cost > 0"):
            clone = {**row, **change(row), "item_id": self.new_id()}
            self.insert("item_master", clone)
            self.used.add(("item_master", record_key([clone["item_id"]])))
            self.log(error_type, "item_master", [clone["item_id"]], "record",
                     row["item_id"], clone["item_id"], expected)
            # Duplicates in a real system collect their own stock. This row is
            # correct data recorded against the wrong material number, so it is
            # not counted as an error, but the migration must not lose it.
            stock = {"item_id": clone["item_id"], "location_id": 6, "shelf": "DUP",
                     "bin": 1, "qty_on_hand": self.rng.randint(1, 25)}
            self.insert("inventory", stock)
            self.used.add(("inventory", record_key([stock[k] for k in KEYS["inventory"]])))

    def material_errors(self):
        self._duplicate_item("exact_duplicate_item", 8, lambda r: {})

        def reformat(r):
            style = self.rng.choice(["nohyphen", "lower", "spaces"])
            if style == "nohyphen":
                return {"item_no": r["item_no"].replace("-", ""), "description": r["description"].upper()}
            if style == "lower":
                return {"item_no": r["item_no"].lower(), "description": "  ".join(r["description"].split(" "))}
            return {"item_no": f" {r['item_no']} ", "description": r["description"].replace("-", " ") + " "}

        self._duplicate_item("reformatted_duplicate_item", 8, reformat)

        def rename(r):
            # Half are a typing slip, half the abbreviations a second clerk
            # would use. Both come with a new item number.
            text = r["description"]
            short = text
            for long_word, abbreviation in ABBREVIATIONS:
                short = short.replace(long_word, abbreviation)
            if short == text or self.rng.random() < 0.5:
                i = self.rng.randrange(1, max(2, len(text) - 2))
                short = text[:i] + text[i + 1] + text[i] + text[i + 2:]
            return {"item_no": "OLD-" + r["item_no"], "description": short}

        self._duplicate_item("renamed_duplicate_item", 6, rename, expected="hard")

        self.mutate("missing_base_uom", "item_master", 10, "base_uom", lambda r: "")
        self.mutate("invalid_base_uom", "item_master", 8, "base_uom",
                    lambda r: self.rng.choice(["EAC", "PCS", "KGS", "EACH"]))
        self.mutate("missing_description", "item_master", 5, "description", lambda r: None)
        self.mutate("negative_cost", "item_master", 5, "std_cost", lambda r: -r["std_cost"], "std_cost > 0")
        self.mutate("price_below_cost", "item_master", 6, "list_price",
                    lambda r: round(r["std_cost"] / 2, 4), "is_sellable AND std_cost > 1 AND list_price > 0")
        self.mutate("cost_keyed_10x", "item_master", 8, "std_cost",
                    lambda r: r["std_cost"] * 10, "std_cost > 0", expected="hard")
        self.mutate("cost_blanked", "item_master", 6, "std_cost", lambda r: 0, "std_cost > 0")
        self.mutate("weight_unit_missing", "item_master", 8, "weight_uom", lambda r: None, "weight IS NOT NULL")
        self.mutate("list_price_slightly_wrong", "item_master", 5, "list_price",
                    lambda r: round(r["list_price"] * type(r["list_price"])("1.2"), 4),
                    "list_price > 0", expected="undetectable")

    # -- bill of materials ---------------------------------------------------
    def bom_errors(self):
        self.mutate("bom_component_not_found", "bom", 10, "component_item_id", lambda r: self.new_id())
        self.mutate("bom_parent_not_found", "bom", 6, "parent_item_id", lambda r: self.new_id())

        # A cycle: add the reverse of an existing line.
        for row in self.pick("bom", 4, "parent_item_id < 900000 AND component_item_id < 900000"):
            line = {**row, "bom_line_id": self.new_id(), "parent_item_id": row["component_item_id"],
                    "component_item_id": row["parent_item_id"], "qty": 1, "uom": "EA"}
            self.insert("bom", line)
            self.used.add(("bom", record_key([line["bom_line_id"]])))
            self.log("bom_cycle", "bom", [line["bom_line_id"]], "component_item_id", None,
                     f"{line['parent_item_id']} contains {line['component_item_id']}")

        self.mutate("bom_bad_quantity", "bom", 8, "qty", lambda r: self.rng.choice([0, -1, -r["qty"]]))

        for row in self.pick("bom", 10):
            copy = {**row, "bom_line_id": self.new_id()}
            self.insert("bom", copy)
            self.used.add(("bom", record_key([copy["bom_line_id"]])))
            self.log("bom_duplicate_line", "bom", [copy["bom_line_id"]], "record",
                     row["bom_line_id"], copy["bom_line_id"])

        self.mutate("bom_missing_uom", "bom", 8, "uom", lambda r: "")
        self.mutate("bom_wrong_uom", "bom", 8, "uom", lambda r: "OZ" if r["uom"] != "OZ" else "IN")
        self.mutate("bom_quantity_extra_zero", "bom", 8, "qty", lambda r: r["qty"] * 10, "qty > 0", expected="hard")
        self.mutate("bom_quantity_off_by_one", "bom", 6, "qty", lambda r: r["qty"] + 1, "qty > 0",
                    expected="undetectable")

        # Swap a component for a different purchased part with the same unit.
        raw = [r for r in self.rows("item_master", "NOT is_made AND NOT is_sellable AND item_id < 900000")]

        def swap(r):
            options = [m["item_id"] for m in raw
                       if m["base_uom"] == r["uom"] and m["item_id"] != r["component_item_id"]]
            return self.rng.choice(options)

        self.mutate("bom_wrong_component", "bom", 6, "component_item_id", swap,
                    f"uom = 'EA' AND component_item_id IN (SELECT item_id FROM {self.dst}.item_master "
                    "WHERE NOT is_made AND NOT is_sellable)", expected="undetectable")

    # -- inventory -----------------------------------------------------------
    def inventory_errors(self):
        self.mutate("negative_stock", "inventory", 8, "qty_on_hand",
                    lambda r: -r["qty_on_hand"], "qty_on_hand > 0")
        self.mutate("stock_orphan_item", "inventory", 8, "item_id", lambda r: self.new_id())
        for row in self.pick("inventory", 8):
            self.insert("inventory", dict(row))
            self.log("duplicate_stock_row", "inventory", [row[k] for k in KEYS["inventory"]], "record",
                     None, row["qty_on_hand"])
        self.mutate("stock_quantity_100x", "inventory", 6, "qty_on_hand",
                    lambda r: r["qty_on_hand"] * 100, "qty_on_hand > 0", expected="hard")

    # -- vendors and purchasing info -----------------------------------------
    def vendor_errors(self):
        for row in self.pick("vendor", 6):
            name = row["name"]
            variant = self.rng.choice([
                name.upper(), name.replace(",", "").replace(".", ""),
                name + (" Inc." if "Inc" not in name else " "),
            ])
            clone = {**row, "vendor_id": self.new_id(), "name": variant}
            self.insert("vendor", clone)
            self.used.add(("vendor", record_key([clone["vendor_id"]])))
            self.log("duplicate_vendor", "vendor", [clone["vendor_id"]], "record",
                     row["vendor_id"], clone["vendor_id"])
        for row in self.pick("vendor", 4):
            field = self.rng.choice(["city", "postal_code"])
            self.set_value("vendor", row, field, "")
            self.log("vendor_missing_address", "vendor", [row["vendor_id"]], field, row[field], "")
        self.mutate("info_record_orphan_vendor", "info_record", 6, "vendor_id", lambda r: self.new_id())

    # -- orders ---------------------------------------------------------------
    def order_errors(self):
        in_open_po = f"po_id IN (SELECT po_id FROM {self.dst}.po_header WHERE {OPEN_PO})"
        order_date = dict(self.con.execute(f"SELECT po_id, order_date FROM {self.dst}.po_header").fetchall())
        for where in (in_open_po, f"NOT {in_open_po}"):
            self.mutate("po_due_before_order", "po_line", 4, "due_date",
                        lambda r: order_date[r["po_id"]].fromordinal(order_date[r["po_id"]].toordinal() - 10),
                        where)
            self.mutate("po_line_total_mismatch", "po_line", 4, "unit_price",
                        lambda r: round(r["unit_price"] * type(r["unit_price"])("1.15"), 4), where)
            self.mutate("po_line_orphan", "po_line", 3, "po_id", lambda r: self.new_id(), where)

        in_open_so = f"so_id IN (SELECT so_id FROM {self.dst}.so_header WHERE {OPEN_SO})"
        for where in (in_open_so, f"NOT {in_open_so}"):
            self.mutate("so_line_total_mismatch", "so_line", 4, "unit_price",
                        lambda r: round(r["unit_price"] * type(r["unit_price"])("1.15"), 4), where)
            self.mutate("so_line_bad_quantity", "so_line", 3, "qty", lambda r: 0, where)

    def run(self) -> pd.DataFrame:
        self.material_errors()
        self.bom_errors()
        self.inventory_errors()
        self.vendor_errors()
        self.order_errors()
        return pd.DataFrame(self.ledger, columns=LEDGER_COLUMNS)


def inject(con, src: str = "erp", dst: str = "dirty", seed: int = SEED) -> pd.DataFrame:
    return Injector(con, src, dst, seed).run()


def main() -> pd.DataFrame:
    con = connect(LEGACY_DB)
    ledger = inject(con)
    con.execute("CREATE SCHEMA IF NOT EXISTS truth")
    con.register("ledger_frame", ledger)
    con.execute("CREATE OR REPLACE TABLE truth.ledger AS SELECT * FROM ledger_frame")
    con.unregister("ledger_frame")
    con.close()
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    ledger.to_csv(OUTPUTS / "error_ledger.csv", index=False)
    return ledger


if __name__ == "__main__":
    frame = main()
    print(f"{len(frame)} errors injected")
    print(frame.groupby(["expected", "error_type"]).size().to_string())
