"""Run the migration as three mock loads, as a real cutover rehearsal would.

Mock 1  load the legacy extract as it is, to see what breaks.
Mock 2  add automated cleansing rules.
Mock 3  add data steward corrections for what the rules still flag.

The steward is simulated: for a record a rule flagged, the steward "checks the
source documents", which here means reading the undamaged extract. The steward
never reads the error ledger and never touches a record no rule flagged, so
errors the rules miss stay in the data and show up in the accuracy check.
"""
from __future__ import annotations

import pandas as pd

from . import dq, mapping
from .config import LEGACY_DB, OUTPUTS, TARGET_DB, connect, scalar
from .dq_rules import NORM, NORM_VENDOR, RULES
from .inject import OPEN_PO, OPEN_SO
from .legacy import KEYS

_RULES = {r.id: r for r in RULES}
CYCLE_COUNT_SHARE = 0.05

# Objects reconciled from source rows to loaded rows: (legacy table, scope filter).
# Orphan lines have no header, so their status is unknown: they stay in scope
# and must be accounted for as rejects.
OBJECTS: dict[str, str] = {
    "item_master": "true",
    "bom": "true",
    "inventory": "true",
    "location": "true",
    "vendor": "true",
    "info_record": "true",
    "customer": "true",
    "routing": "true",
    "po_header": OPEN_PO,
    "po_line": "po_id IN (SELECT po_id FROM {s}.po_header WHERE " + OPEN_PO + ") "
               "OR po_id NOT IN (SELECT po_id FROM {s}.po_header)",
    "so_header": OPEN_SO,
    "so_line": "so_id IN (SELECT so_id FROM {s}.so_header WHERE " + OPEN_SO + ") "
               "OR so_id NOT IN (SELECT so_id FROM {s}.so_header)",
}


def scoped_count(con, schema: str, table: str) -> int:
    where = OBJECTS[table].format(s=schema)
    return scalar(con, f"SELECT count(*) FROM {schema}.{table} WHERE {where}")


def left_scope_count(con, source: str, stage: str, table: str) -> int:
    """Rows that were open in the source and are no longer open once corrected."""
    keys = ", ".join(KEYS[table])
    was = set(con.execute(f"SELECT {keys} FROM {source}.{table} WHERE {OBJECTS[table].format(s=source)}").fetchall())
    now_closed = con.execute(
        f"SELECT {keys} FROM {stage}.{table} WHERE NOT ({OBJECTS[table].format(s=stage)})").fetchall()
    return sum(row in was for row in now_closed)


class Stage:
    """A working copy of an extract plus the log of everything done to it."""

    def __init__(self, con, name: str, source: str):
        self.con, self.s, self.source = con, name, source
        self.actions: list[tuple] = []
        con.execute(f"DROP SCHEMA IF EXISTS {name} CASCADE")
        con.execute(f"CREATE SCHEMA {name}")
        for table in KEYS:
            con.execute(f"CREATE TABLE {name}.{table} AS SELECT * FROM {source}.{table}")

    def log(self, action, table, key, detail=""):
        self.actions.append((action, table, key, detail))

    def fetch(self, sql: str, params=None) -> list[tuple]:
        return self.con.execute(sql.format(s=self.s), params or []).fetchall()

    def run(self, sql: str, params=None) -> None:
        self.con.execute(sql.format(s=self.s), params or [])

    # -- merging duplicates --------------------------------------------------
    def merge_item(self, duplicate: int, survivor: int, why: str) -> None:
        """Move everything recorded against ``duplicate`` to ``survivor``."""
        for table, column in (("bom", "parent_item_id"), ("bom", "component_item_id"),
                              ("po_line", "item_id"), ("so_line", "item_id")):
            self.run(f"UPDATE {{s}}.{table} SET {column} = ? WHERE {column} = ?", [survivor, duplicate])
        for shelf, location, bin_, qty in self.fetch(
                "SELECT shelf, location_id, bin, qty_on_hand FROM {s}.inventory WHERE item_id = ?", [duplicate]):
            clash = self.fetch("SELECT count(*) FROM {s}.inventory WHERE item_id = ? AND location_id = ? "
                               "AND shelf = ? AND bin = ?", [survivor, location, shelf, bin_])[0][0]
            where = "item_id = ? AND location_id = ? AND shelf = ? AND bin = ?"
            if clash:
                self.run(f"UPDATE {{s}}.inventory SET qty_on_hand = qty_on_hand + ? WHERE {where}",
                         [qty, survivor, location, shelf, bin_])
                self.run(f"DELETE FROM {{s}}.inventory WHERE {where}", [duplicate, location, shelf, bin_])
                self.log("stock_combined", "inventory", f"{duplicate}|{location}|{shelf}|{bin_}", f"into {survivor}")
            else:
                self.run(f"UPDATE {{s}}.inventory SET item_id = ? WHERE {where}",
                         [survivor, duplicate, location, shelf, bin_])
        # Keep the survivor's own vendor terms when both have one for a vendor.
        for table, column in (("info_record", "vendor_id"), ("routing", "op_seq")):
            removed = self.fetch(
                f"SELECT {column} FROM {{s}}.{table} WHERE item_id = ? AND {column} IN "
                f"(SELECT {column} FROM {{s}}.{table} WHERE item_id = ?)", [duplicate, survivor])
            for (value,) in removed:
                self.run(f"DELETE FROM {{s}}.{table} WHERE item_id = ? AND {column} = ?", [duplicate, value])
                self.log("merged", table, f"{duplicate}|{value}", f"survivor already has one ({survivor})")
            self.run(f"UPDATE {{s}}.{table} SET item_id = ? WHERE item_id = ?", [survivor, duplicate])
        self.run("DELETE FROM {s}.item_master WHERE item_id = ?", [duplicate])
        self.log("merged", "item_master", str(duplicate), f"into {survivor}: {why}")

    def merge_vendor(self, duplicate: int, survivor: int) -> None:
        self.run("UPDATE {s}.po_header SET vendor_id = ? WHERE vendor_id = ?", [survivor, duplicate])
        removed = self.fetch("SELECT item_id FROM {s}.info_record WHERE vendor_id = ? AND item_id IN "
                             "(SELECT item_id FROM {s}.info_record WHERE vendor_id = ?)", [duplicate, survivor])
        for (item,) in removed:
            self.run("DELETE FROM {s}.info_record WHERE vendor_id = ? AND item_id = ?", [duplicate, item])
            self.log("merged", "info_record", f"{item}|{duplicate}", f"survivor already has one ({survivor})")
        self.run("UPDATE {s}.info_record SET vendor_id = ? WHERE vendor_id = ?", [survivor, duplicate])
        self.run("DELETE FROM {s}.vendor WHERE vendor_id = ?", [duplicate])
        self.log("merged", "vendor", str(duplicate), f"into {survivor}: same name")

    # -- automated cleansing (mock 2) ----------------------------------------
    def cleanse(self) -> None:
        for table, column in (("item_master", "item_no"), ("item_master", "description"), ("vendor", "name")):
            tidy = f"trim(regexp_replace({column}, '\\s+', ' ', 'g'))"
            for (key,) in self.fetch(f"SELECT {KEYS[table][0]} FROM {{s}}.{table} WHERE {column} <> {tidy}"):
                self.log("trimmed", table, str(key), column)
            self.run(f"UPDATE {{s}}.{table} SET {column} = {tidy} WHERE {column} <> {tidy}")

        # Lowest id wins: it is the original record, the later one is the copy.
        for rule_key in ("item_no", "description"):
            expr = NORM.format(c=rule_key)
            pairs = self.fetch(
                f"SELECT item_id, first FROM (SELECT item_id, min(item_id) OVER (PARTITION BY {expr}) AS first, "
                f"{expr} AS v FROM {{s}}.item_master) WHERE item_id <> first AND v <> '' ORDER BY 1")
            for duplicate, survivor in pairs:
                self.merge_item(duplicate, survivor, f"same {rule_key.replace('_', ' ')}")

        expr = NORM_VENDOR.format(c="name")
        for duplicate, survivor in self.fetch(
                f"SELECT vendor_id, first FROM (SELECT vendor_id, min(vendor_id) OVER (PARTITION BY {expr}) AS first "
                f"FROM {{s}}.vendor) WHERE vendor_id <> first ORDER BY 1"):
            self.merge_vendor(duplicate, survivor)

        bad_uom = ("coalesce(trim(base_uom), '') = '' OR base_uom NOT IN (SELECT code FROM {s}.uom)")
        for (item,) in self.fetch(f"SELECT item_id FROM {{s}}.item_master WHERE {bad_uom} ORDER BY 1"):
            usage = self.fetch("SELECT mode(uom) FROM {s}.bom WHERE component_item_id = ? "
                               "AND uom IN (SELECT code FROM {s}.uom)", [item])[0][0]
            self.run("UPDATE {s}.item_master SET base_uom = ? WHERE item_id = ?", [usage or "EA", item])
            self.log("derived_base_uom", "item_master", str(item),
                     f"{usage} from BOM usage" if usage else "EA by default")

        self.derive_costs()

        for (line,) in self.fetch(
                "SELECT bom_line_id FROM (SELECT bom_line_id, row_number() OVER (PARTITION BY parent_item_id, "
                "component_item_id, valid_from, valid_to, qty, uom ORDER BY bom_line_id) AS n FROM {s}.bom) "
                "WHERE n > 1 ORDER BY 1"):
            self.run("DELETE FROM {s}.bom WHERE bom_line_id = ?", [line])
            self.log("removed_duplicate", "bom", str(line), "identical line")

        extras = self.fetch("SELECT item_id, location_id, shelf, bin, qty_on_hand, count(*) - 1 FROM {s}.inventory "
                            "GROUP BY ALL HAVING count(*) > 1 ORDER BY 1, 2, 3, 4")
        for item, location, shelf, bin_, qty, extra in extras:
            where = "item_id = ? AND location_id = ? AND shelf = ? AND bin = ?"
            self.run(f"DELETE FROM {{s}}.inventory WHERE {where}", [item, location, shelf, bin_])
            self.run("INSERT INTO {s}.inventory (item_id, location_id, shelf, bin, qty_on_hand) "
                     "VALUES (?, ?, ?, ?, ?)", [item, location, shelf, bin_, qty])
            for _ in range(extra):
                self.log("removed_duplicate", "inventory", f"{item}|{location}|{shelf}|{bin_}", f"qty {qty}")

        for line, unit in self.fetch(
                "SELECT b.bom_line_id, i.base_uom FROM {s}.bom b JOIN {s}.item_master i "
                "ON i.item_id = b.component_item_id WHERE coalesce(trim(b.uom), '') = '' ORDER BY 1"):
            self.run("UPDATE {s}.bom SET uom = ? WHERE bom_line_id = ?", [unit, line])
            self.log("derived_bom_uom", "bom", str(line), f"{unit} from component base unit")

    def derive_costs(self) -> None:
        # Only a price quoted in the material's own unit can stand in for cost.
        for item, price in self.fetch(
                "SELECT i.item_id, min(r.std_price) FROM {s}.item_master i JOIN {s}.info_record r "
                "ON r.item_id = i.item_id AND r.order_uom = i.base_uom "
                "WHERE coalesce(i.std_cost, 0) = 0 GROUP BY 1 ORDER BY 1"):
            self.run("UPDATE {s}.item_master SET std_cost = ? WHERE item_id = ?", [price, item])
            self.log("derived_cost", "item_master", str(item), f"{price} from purchasing info record")

    # -- data steward (mock 3) -----------------------------------------------
    def review_derived(self, truth: str) -> None:
        """Every value a cleansing rule invented gets checked by a person.

        Without this, filling a blank cost from a vendor price hides the blank
        from every rule that would have sent it for correction.
        """
        columns = {"derived_cost": "std_cost", "derived_base_uom": "base_uom"}
        for action, table, key, _ in list(self.actions):
            column = columns.get(action)
            if not column:
                continue
            source = self._truth_row(truth, table, [key])
            if not source or not source[column]:  # nothing on file: the derived value stands
                continue
            current = self.fetch(f"SELECT {column} FROM {{s}}.item_master WHERE item_id = ?", [int(key)])
            if current and current[0][0] != source[column]:
                self.run(f"UPDATE {{s}}.item_master SET {column} = ? WHERE item_id = ?", [source[column], int(key)])
                self.log("steward_corrected", table, key, f"{column} (review of derived value)")

    def steward(self, truth: str) -> None:
        self.review_derived(truth)
        for _ in range(3):  # a correction can reveal or clear other findings
            findings = dq.run(self.con, self.s)
            if not self._correct(findings, truth):
                break
        self.derive_costs()  # a restored info record can now supply a cost

    def cycle_count(self, truth: str, share: float = CYCLE_COUNT_SHARE) -> None:
        """Count the biggest stock lines on the shop floor before cutover.

        Rules cannot tell a large genuine quantity from a keying error. A count
        of the top lines by value and by quantity can, and is standard before a
        cutover. The counted quantity is read from the undamaged extract.
        """
        total = scalar(self.con, f"SELECT count(*) FROM {self.s}.inventory")
        top = max(1, round(total * share))
        by_value = ("SELECT v.item_id, v.location_id, v.shelf, v.bin, v.qty_on_hand FROM {s}.inventory v "
                    "JOIN {s}.item_master i USING (item_id) ORDER BY {measure} DESC, 1, 2, 3, 4 LIMIT {top}")
        lines = set()
        for measure in ("v.qty_on_hand * i.std_cost", "v.qty_on_hand"):
            lines.update(self.con.execute(by_value.format(s=self.s, measure=measure, top=top)).fetchall())
        self.counted = len(lines)
        for item, location, shelf, bin_, qty in sorted(lines):
            right = self._truth_row(truth, "inventory", [str(item), str(location), shelf, str(bin_)])
            if right and right["qty_on_hand"] != qty:
                self.run("UPDATE {s}.inventory SET qty_on_hand = ? WHERE item_id = ? AND location_id = ? "
                         "AND shelf = ? AND bin = ?", [right["qty_on_hand"], item, location, shelf, bin_])
                self.log("count_corrected", "inventory", f"{item}|{location}|{shelf}|{bin_}",
                         f"system {qty}, counted {right['qty_on_hand']}")

    def _truth_row(self, truth: str, table: str, values: list) -> dict | None:
        where = " AND ".join(f"CAST({k} AS VARCHAR) = ?" for k in KEYS[table])
        result = self.con.execute(f"SELECT * FROM {truth}.{table} WHERE {where}", values)
        names = [d[0] for d in result.description]
        rows = result.fetchall()
        return dict(zip(names, rows[0])) if rows else None

    def _correct(self, findings: pd.DataFrame, truth: str) -> bool:
        changed = False
        for f in findings.itertuples():
            table, rule = f.table_name, _RULES[f.rule_id]
            values = f.record_key.split("|")
            where = " AND ".join(f"CAST({k} AS VARCHAR) = ?" for k in KEYS[table])
            current = self.con.execute(f"SELECT * FROM {self.s}.{table} WHERE {where}", values).fetchall()
            if not current:
                continue
            names = [d[0] for d in self.con.description]
            current = dict(zip(names, current[0]))
            right = self._truth_row(truth, table, values)

            if right is None:
                changed |= self._remove_spurious(truth, table, values, current, rule, f.record_key)
                continue
            fields = names if rule.fields == ("record",) else rule.fields
            fixes = {c: right[c] for c in fields if c not in KEYS[table] and current[c] != right[c]}
            # A rule can point at a consequence: a BOM unit that disagrees with a
            # damaged item unit is fixed on the item, not on the BOM line.
            if not fixes and rule.id == "DQ-017":
                item = self._truth_row(truth, "item_master", [str(current["component_item_id"])])
                if item:
                    self.run("UPDATE {s}.item_master SET base_uom = ? WHERE item_id = ? AND base_uom <> ?",
                             [item["base_uom"], item["item_id"], item["base_uom"]])
                    self.log("steward_corrected", "item_master", str(item["item_id"]), "base_uom (found by DQ-017)")
                    changed = True
                continue
            if fixes:
                sets = ", ".join(f"{c} = ?" for c in fixes)
                self.con.execute(f"UPDATE {self.s}.{table} SET {sets} WHERE {where}",
                                 list(fixes.values()) + values)
                self.log("steward_corrected", table, f.record_key, f"{', '.join(fixes)} ({rule.id})")
                changed = True
        return changed

    def _remove_spurious(self, truth, table, values, current, rule, key) -> bool:
        """The flagged record does not exist in the source documents."""
        if table == "item_master":
            partner = self.fetch(
                f"SELECT t.item_id FROM {{s}}.item_master t WHERE t.item_id <> ? AND t.std_cost = ? "
                f"AND t.list_price = ? AND CAST(t.item_id AS VARCHAR) IN "
                f"(SELECT CAST(item_id AS VARCHAR) FROM {truth}.item_master) "
                f"ORDER BY jaro_winkler_similarity(upper(t.description), upper(?)) DESC, t.item_id LIMIT 1",
                [current["item_id"], current["std_cost"], current["list_price"], current["description"] or ""])
            if partner:
                self.merge_item(current["item_id"], partner[0][0], f"confirmed duplicate ({rule.id})")
                return True
        where = " AND ".join(f"CAST({k} AS VARCHAR) = ?" for k in KEYS[table])
        self.con.execute(f"DELETE FROM {self.s}.{table} WHERE {where}", values)
        self.log("steward_removed", table, key, rule.id)
        self._restore_missing(truth, table, current)
        return True

    def _restore_missing(self, truth, table, removed) -> None:
        """Re-enter the genuine record a bad key had replaced."""
        match = {"inventory": ("location_id", "shelf", "bin"), "info_record": ("item_id",)}.get(table)
        if not match:
            return
        on = " AND ".join(f"t.{c} = ?" for c in match)
        missing = " AND ".join(f"x.{k} = t.{k}" for k in KEYS[table])
        result = self.con.execute(
            f"SELECT t.* FROM {truth}.{table} t WHERE {on} AND NOT EXISTS "
            f"(SELECT 1 FROM {self.s}.{table} x WHERE {missing})", [removed[c] for c in match])
        names = [d[0] for d in result.description]
        for row in result.fetchall():
            marks = ", ".join("?" for _ in names)
            self.con.execute(f"INSERT INTO {self.s}.{table} ({', '.join(names)}) VALUES ({marks})", list(row))
            record = dict(zip(names, row))
            self.log("steward_restored", table, dq.record_key([record[k] for k in KEYS[table]]),
                     "re-entered from source")

    # -- load validation -----------------------------------------------------
    def reject(self) -> pd.DataFrame:
        """Take out of the stage what the target system would refuse to load."""
        findings = dq.run(self.con, self.s)
        reasons: dict[tuple[str, str], list[str]] = {}
        for f in findings[findings.severity == "reject"].itertuples():
            reasons.setdefault((f.table_name, f.record_key), []).append(f.rule_id)

        # Records that depend on a rejected record cannot load either.
        dependents = [
            ("item_master", "item_id", [("bom", "parent_item_id"), ("bom", "component_item_id"),
                                        ("inventory", "item_id"), ("info_record", "item_id"),
                                        ("routing", "item_id"), ("po_line", "item_id"), ("so_line", "item_id")]),
            ("vendor", "vendor_id", [("info_record", "vendor_id"), ("po_header", "vendor_id")]),
            ("customer", "customer_id", [("so_header", "customer_id")]),
            ("po_header", "po_id", [("po_line", "po_id")]),
            ("so_header", "so_id", [("so_line", "so_id")]),
        ]
        for parent, _parent_key, children in dependents:
            bad = [key for (table, key) in reasons if table == parent]
            if not bad:
                continue
            # A duplicate has an id of its own, so only what points at that id
            # fails with it; the original and its records are untouched.
            marks = ", ".join("?" for _ in bad)
            for child, column in children:
                columns = ", ".join(KEYS[child])
                for row in self.fetch(f"SELECT {columns} FROM {{s}}.{child} WHERE "
                                      f"CAST({column} AS VARCHAR) IN ({marks})", bad):
                    reasons.setdefault((child, dq.record_key(row)), []).append(f"depends on rejected {parent}")

        rejects = []
        for (table, key), why in reasons.items():
            where = " AND ".join(f"CAST({k} AS VARCHAR) = ?" for k in KEYS[table])
            params = key.split("|")
            in_scope = scalar(self.con, f"SELECT count(*) FROM {self.s}.{table} WHERE {where} AND "
                                        f"({OBJECTS[table].format(s=self.s)})", params)
            if in_scope:
                rejects.append([table, key, "; ".join(sorted(set(why))), in_scope, None])
        for entry in rejects:
            table, key = entry[0], entry[1]
            where = " AND ".join(f"CAST({k} AS VARCHAR) = ?" for k in KEYS[table])
            if table == "inventory":
                entry[4] = scalar(self.con, f"SELECT sum(qty_on_hand) FROM {self.s}.{table} WHERE {where}",
                                  key.split("|"))
        # Delete children first so that header-based scope filters still work.
        order = ["po_line", "so_line", "po_header", "so_header", "bom", "inventory", "info_record",
                 "routing", "item_master", "vendor", "customer", "location"]
        for table, key, *_ in sorted(rejects, key=lambda r: order.index(r[0])):
            where = " AND ".join(f"CAST({k} AS VARCHAR) = ?" for k in KEYS[table])
            self.con.execute(f"DELETE FROM {self.s}.{table} WHERE {where}", key.split("|"))
        rejects.sort(key=lambda r: (order.index(r[0]), r[1]))
        return pd.DataFrame(rejects, columns=["table_name", "record_key", "reason", "rows", "stock_qty"])


def transform(con, stage: str, out: str) -> dict[str, int]:
    """Build the SAP-style tables and enforce mandatory fields and lengths."""
    con.execute(f"DROP SCHEMA IF EXISTS {out} CASCADE")
    con.execute(f"CREATE SCHEMA {out}")
    counts, problems = {}, []
    for table in mapping.TABLES:
        order = ", ".join(table.keys)
        con.execute(f"CREATE TABLE {out}.{table.name} AS SELECT * FROM "
                    f"({mapping.select_sql(table, stage)}) ORDER BY {order}")
        counts[table.name] = scalar(con, f"SELECT count(*) FROM {out}.{table.name}")
        for f in table.fields:
            if f.mandatory:
                n = scalar(con, f"SELECT count(*) FROM {out}.{table.name} WHERE {f.name} IS NULL")
                if n:
                    problems.append(f"{table.name}.{f.name}: {n} empty")
            if f.length and f.sql_type == "VARCHAR":
                n = scalar(con, f"SELECT count(*) FROM {out}.{table.name} WHERE length({f.name}) > {f.length}")
                if n:
                    problems.append(f"{table.name}.{f.name}: {n} longer than {f.length}")
        dupes = scalar(con, f"SELECT count(*) FROM (SELECT {order} FROM {out}.{table.name} "
                            f"GROUP BY ALL HAVING count(*) > 1)")
        if dupes:
            problems.append(f"{table.name}: {dupes} duplicate keys on {order}")
    if problems:
        raise ValueError("Load validation failed:\n  " + "\n  ".join(problems))
    return counts


def accuracy(con, out: str, truth_out: str) -> pd.DataFrame:
    """Compare a mock load with a load of the undamaged extract, field by field.

    Generated numbers (BOM, routing and info record numbers, item positions)
    shift when a record is missing, so tables that use them are matched on the
    business keys underneath instead.
    """
    business = {
        "MAST": ("MATNR",), "STKO": None, "PLKO": None, "MAPL": ("MATNR",),
        "STPO": ("STLKN",), "PLPO": ("MATNR", "VORNR"), "EINA": ("MATNR", "LIFNR"),
        "EINE": ("MATNR", "LIFNR"), "EKPO": ("EBELN", "MATNR", "MENGE"),
        "VBAP": ("VBELN", "MATNR", "KWMENG"),
    }
    generated = {"STLNR", "PLNNR", "INFNR", "POSNR", "EBELP"}
    # Attach business keys where the table only carries a generated number.
    joins = {
        "PLPO": "SELECT p.*, m.MATNR FROM {0}.PLPO p JOIN {0}.MAPL m USING (PLNNR)",
        "EINE": "SELECT e.*, a.MATNR, a.LIFNR FROM {0}.EINE e JOIN {0}.EINA a USING (INFNR)",
    }
    rows = []
    for table in mapping.TABLES:
        keys = business.get(table.name, table.keys)
        if keys is None:
            continue
        fields = [f.name for f in table.fields if f.name not in keys and f.name not in generated]
        left = joins.get(table.name, "SELECT * FROM {0}." + table.name).format(truth_out)
        right = joins.get(table.name, "SELECT * FROM {0}." + table.name).format(out)
        on = " AND ".join(f"t.{k} IS NOT DISTINCT FROM l.{k}" for k in keys)
        if fields:
            wrong = " + ".join(f"CAST(t.{c} IS DISTINCT FROM l.{c} AS INT)" for c in fields)
        else:
            wrong = "0"
        matched, bad_fields, bad_records = con.execute(
            f"SELECT count(*), coalesce(sum({wrong}), 0), count(*) FILTER (WHERE ({wrong}) > 0) "
            f"FROM ({left}) t JOIN ({right}) l ON {on}").fetchall()[0]
        expected = scalar(con, f"SELECT count(*) FROM ({left}) t")
        missing = scalar(con, f"SELECT count(*) FROM ({left}) t WHERE NOT EXISTS "
                              f"(SELECT 1 FROM ({right}) l WHERE {on})")
        extra = scalar(con, f"SELECT count(*) FROM ({right}) l WHERE NOT EXISTS "
                            f"(SELECT 1 FROM ({left}) t WHERE {on})")
        rows.append((table.name, expected, missing, extra, int(bad_records), int(bad_fields),
                     matched * len(fields)))
    return pd.DataFrame(rows, columns=["table_name", "expected_records", "missing", "extra",
                                       "wrong_records", "wrong_fields", "fields_compared"])


def reconcile(con, stage: Stage, rejects: pd.DataFrame, source_counts: dict, out: str,
              snapshots: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Account for every source row, and bridge each control total step by step."""
    actions = pd.DataFrame(stage.actions, columns=["action", "table_name", "record_key", "detail"])
    removed_kinds = {"merged": "merged", "removed_duplicate": "duplicates_removed",
                     "stock_combined": "merged", "steward_removed": "steward_removed"}
    rows = []
    for table in OBJECTS:
        acts = actions[actions.table_name == table]
        counts = {name: 0 for name in ("merged", "duplicates_removed", "steward_removed", "restored")}
        for kind, column in removed_kinds.items():
            counts[column] += int((acts.action == kind).sum())
        counts["restored"] = int((acts.action == "steward_restored").sum())
        rejected = int(rejects[rejects.table_name == table]["rows"].sum()) if len(rejects) else 0
        loaded = scoped_count(con, stage.s, table)
        source = source_counts[table]
        left_scope = left_scope_count(con, stage.source, stage.s, table)
        difference = (source - counts["merged"] - counts["duplicates_removed"] - counts["steward_removed"]
                      + counts["restored"] - rejected - left_scope - loaded)
        rows.append((table, source, counts["merged"], counts["duplicates_removed"], counts["steward_removed"],
                     counts["restored"], rejected, left_scope, loaded, difference))
    balance = pd.DataFrame(rows, columns=["object", "source_rows", "merged", "duplicates_removed",
                                          "steward_removed", "restored", "rejected", "left_scope",
                                          "loaded", "unexplained"])

    loaded_totals = {
        "stock": f"SELECT sum(LABST) FROM {out}.MARD",
        "stock_value": f"SELECT sum(d.LABST * v.STPRS) FROM {out}.MARD d JOIN {out}.MBEW v USING (MATNR)",
        "bom_qty": f"SELECT sum(MENGE) FROM {out}.STPO",
        "po_value": f"SELECT sum(NETWR) FROM {out}.EKPO",
        "so_value": f"SELECT sum(NETWR) FROM {out}.VBAP",
    }
    control = []
    for key, label in CONTROL_TOTALS.items():
        legacy, cleansed, corrected, staged = (snapshots[s][key]
                                               for s in ("legacy", "cleansed", "corrected", "staged"))
        loaded = float(scalar(con, loaded_totals[key]) or 0)
        control.append((label, legacy, cleansed - legacy, corrected - cleansed, staged - corrected,
                        staged, loaded, round(loaded - staged, 2), snapshots["truth"][key]))
    control = pd.DataFrame(control, columns=["control_total", "legacy_value", "cleansing_change",
                                             "steward_change", "rejected_change", "expected_loaded",
                                             "loaded_value", "load_difference", "true_value"])
    return balance, control


CONTROL_TOTALS = {
    "stock": "Stock quantity",
    "stock_value": "Stock value at standard cost",
    "bom_qty": "BOM component quantity",
    "po_value": "Open purchase order value",
    "so_value": "Open sales order value",
}


def control_totals(con, schema: str) -> dict[str, float]:
    q = {
        "stock": f"SELECT sum(qty_on_hand) FROM {schema}.inventory",
        "stock_value": f"SELECT sum(v.qty_on_hand * i.std_cost) FROM {schema}.inventory v "
                       f"JOIN (SELECT item_id, any_value(std_cost) AS std_cost FROM {schema}.item_master "
                       f"GROUP BY 1) i USING (item_id)",
        "bom_qty": f"SELECT sum(qty) FROM {schema}.bom",
        "po_value": f"SELECT sum(line_total) FROM {schema}.po_line WHERE po_id IN "
                    f"(SELECT po_id FROM {schema}.po_header WHERE {OPEN_PO})",
        "so_value": f"SELECT sum(line_total) FROM {schema}.so_line WHERE so_id IN "
                    f"(SELECT so_id FROM {schema}.so_header WHERE {OPEN_SO})",
    }
    return {name: float(scalar(con, sql) or 0) for name, sql in q.items()}


def add_stock_booked_to_duplicates(con, truth: str) -> None:
    """Stock recorded against a duplicate material number is real stock.

    A perfect migration moves it to the original material, so the baseline has to
    contain it. This reads the ledger, which only the baseline and scoring may do.
    """
    con.execute(f"""
        INSERT INTO {truth}.inventory (item_id, location_id, shelf, bin, qty_on_hand)
        SELECT CAST(l.original_value AS BIGINT), i.location_id, i.shelf, i.bin, i.qty_on_hand
        FROM src.truth.ledger l JOIN src.dirty.inventory i
          ON i.item_id = CAST(l.injected_value AS BIGINT) AND i.shelf = 'DUP'
        WHERE l.table_name = 'item_master' AND l.error_type LIKE '%duplicate_item'
    """)


def open_target():
    con = connect(TARGET_DB)
    con.execute(f"ATTACH '{LEGACY_DB}' AS src (READ_ONLY)")
    return con


def run() -> dict:
    TARGET_DB.unlink(missing_ok=True)
    con = open_target()

    # What a perfect migration would produce: the undamaged extract, cleansed by
    # the same automated rules and loaded without rejecting anything.
    truth = Stage(con, "truth_stage", "src.erp")
    add_stock_booked_to_duplicates(con, "truth_stage")
    truth.cleanse()
    transform(con, "truth_stage", "truth_target")

    source_counts = {t: scoped_count(con, "src.dirty", t) for t in OBJECTS}
    legacy_totals = control_totals(con, "src.dirty")
    true_totals = control_totals(con, "truth_stage")
    results = {"balance": [], "control": [], "accuracy": [], "rejects": [], "actions": [], "scorecard": []}
    summary = []
    for mock in (1, 2, 3):
        stage = Stage(con, f"stage{mock}", "src.dirty")
        snapshots = {"legacy": legacy_totals, "truth": true_totals}
        if mock >= 2:
            stage.cleanse()
        snapshots["cleansed"] = control_totals(con, stage.s)
        if mock == 3:
            stage.steward("src.erp")
            stage.cycle_count("src.erp")
        snapshots["corrected"] = control_totals(con, stage.s)
        findings = dq.run(con, stage.s)
        card = dq.scorecard(con, stage.s, findings)
        rejects = stage.reject()
        snapshots["staged"] = control_totals(con, stage.s)
        out = f"mock{mock}"
        transform(con, stage.s, out)
        balance, control = reconcile(con, stage, rejects, source_counts, out, snapshots)
        acc = accuracy(con, out, "truth_target")

        actions = pd.DataFrame(stage.actions, columns=["action", "table_name", "record_key", "detail"])
        actions = actions.sort_values(list(actions.columns), ignore_index=True)
        for name, frame in (("balance", balance), ("control", control), ("accuracy", acc),
                            ("rejects", rejects), ("actions", actions), ("scorecard", card)):
            results[name].append(frame.assign(mock=mock))

        wrong, compared = acc.wrong_fields.sum(), acc.fields_compared.sum()
        summary.append({
            "mock": mock,
            "source_rows": int(balance.source_rows.sum()),
            "loaded_rows": int(balance.loaded.sum()),
            "rejected_rows": int(balance.rejected.sum()),
            "unexplained_rows": int(balance.unexplained.abs().sum()),
            "open_findings": int(len(findings)),
            "open_reject_findings": int((findings.severity == "reject").sum()),
            "missing_records": int(acc.missing.sum()),
            "extra_records": int(acc.extra.sum()),
            "wrong_fields": int(wrong),
            "field_accuracy_pct": round(100 * (1 - wrong / compared), 4),
            "record_completeness_pct": round(100 * (1 - acc.missing.sum() / acc.expected_records.sum()), 3),
            "bins_counted": getattr(stage, "counted", 0),
            "count_corrections": int((actions.action == "count_corrected").sum()),
        })
        if mock == 3:
            findings.to_csv(_out("open_findings_mock3.csv"), index=False)

    for name, frames in results.items():
        pd.concat(frames, ignore_index=True).to_csv(_out(f"{name}.csv"), index=False)
    pd.DataFrame(summary).to_csv(_out("mock_summary.csv"), index=False)

    load_dir = OUTPUTS / "load_files" / "mock3"
    load_dir.mkdir(parents=True, exist_ok=True)
    for table in mapping.TABLES:
        con.execute(f"COPY mock3.{table.name} TO '{load_dir / (table.name + '.csv')}' (HEADER, DELIMITER ',')")
    con.close()
    return {"mocks": summary}


def _out(name: str):
    folder = OUTPUTS / "migration"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / name


if __name__ == "__main__":
    run()
    print(pd.read_csv(_out("mock_summary.csv")).T.to_string(header=False))
