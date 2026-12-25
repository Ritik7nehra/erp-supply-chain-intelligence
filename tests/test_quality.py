"""Business rules, error injection and scoring (FR-02, FR-03, FR-04)."""
from __future__ import annotations

import ast
import inspect

import duckdb
import pandas as pd
import pytest

from pipeline import dq, dq_rules, inject, migrate, score
from pipeline.config import LEGACY_DB, SEED
from pipeline.dq_rules import RULES
from pipeline.legacy import KEYS

needs_data = pytest.mark.skipif(not LEGACY_DB.exists(), reason="run the pipeline first")
BY_ID = {r.id: r for r in RULES}


def injected_copy(seed: int = SEED):
    """The legacy extract (read only) and a damaged copy of it in memory."""
    con = duckdb.connect()
    con.execute(f"ATTACH '{LEGACY_DB}' AS source (READ_ONLY)")
    ledger = inject.inject(con, src="source.erp", dst="dirty", seed=seed)
    return con, ledger


@pytest.fixture(scope="module")
def damaged():
    con, ledger = injected_copy()
    yield con, ledger
    con.close()


def rows(con, table: str, schema: str, key: str) -> list[dict]:
    where = " AND ".join(f"CAST({k} AS VARCHAR) = ?" for k in KEYS[table])
    result = con.execute(f"SELECT * FROM {schema}.{table} WHERE {where}", key.split("|"))
    names = [d[0] for d in result.description]
    return [dict(zip(names, r)) for r in result.fetchall()]


# -- the rules on their own ----------------------------------------------------
def test_cycle_rule_finds_loops_and_nothing_else():
    edges = [(1, 10, 20), (2, 20, 30), (3, 30, 10),   # a three-item loop
             (4, 40, 40),                             # an item containing itself
             (5, 50, 60), (6, 50, 70), (7, 60, 70),   # a diamond, not a loop
             (8, 30, 80)]                             # leaves the loop, not part of it
    assert sorted(dq.cycle_edges(edges)) == [1, 2, 3, 4]


def test_cycle_rule_copes_with_very_deep_structures():
    chain = [(i, i, i + 1) for i in range(20000)]
    assert dq.cycle_edges(chain) == []
    assert len(dq.cycle_edges(chain + [(20000, 20000, 0)])) == 20001


def test_formatting_differences_still_count_as_duplicates():
    con = duckdb.connect()
    con.execute("CREATE SCHEMA t")
    con.execute("CREATE TABLE t.item_master (item_id INT, item_no VARCHAR, description VARCHAR)")
    con.execute("INSERT INTO t.item_master VALUES (1, 'BA-8327', 'Bearing Ball'), (2, ' ba8327 ', 'x'), "
                "(3, 'CA-1000', 'bearing  ball'), (4, 'CA-2000', 'Bearing Race'), (5, '', ''), (6, '', '')")
    con.execute("CREATE TABLE t.vendor (vendor_id INT, name VARCHAR)")
    con.execute("INSERT INTO t.vendor VALUES (1, 'Proseware, Inc.'), (2, 'PROSEWARE'), (3, 'Proseware Cycles'), "
                "(4, 'Inc Logistics'), (5, 'Logistics Co')")
    found = dq.run(con, "t", [BY_ID["DQ-001"], BY_ID["DQ-002"], BY_ID["DQ-023"]])
    flagged = {rule: set(group.record_key) for rule, group in found.groupby("rule_id")}
    assert flagged == {"DQ-001": {"2"}, "DQ-002": {"3"}, "DQ-023": {"2", "5"}}
    con.close()


def test_rules_never_read_the_answer_key():
    for module in (dq, dq_rules):
        imports = {node.module for node in ast.walk(ast.parse(inspect.getsource(module)))
                   if isinstance(node, ast.ImportFrom)}
        assert not imports & {"inject", "score"}
    for rule in RULES:
        assert "truth" not in (rule.sql or "") and "ledger" not in (rule.sql or "")


def test_only_the_accuracy_baseline_reads_the_ledger():
    whole = inspect.getsource(migrate)
    baseline = inspect.getsource(migrate.add_stock_booked_to_duplicates)
    assert whole.count("truth.ledger") == baseline.count("truth.ledger") > 0


def test_scoring_needs_the_right_record_and_the_right_field():
    ledger = pd.DataFrame([
        ("E1", "negative_cost", "item_master", "5", "std_cost", "2", "-2", "detectable"),
        ("E2", "invalid_base_uom", "item_master", "6", "base_uom", "EA", "PCS", "detectable"),
        ("E3", "cost_blanked", "item_master", "7", "std_cost", "3", "0", "detectable"),
    ], columns=inject.LEDGER_COLUMNS)

    def finding(rule, key):
        return (rule, BY_ID[rule].table, key, BY_ID[rule].severity, BY_ID[rule].dimension)

    names = ["rule_id", "table_name", "record_key", "severity", "dimension"]
    findings = pd.DataFrame([finding("DQ-006", "5"), finding("DQ-005", "6"), finding("DQ-008", "7"),
                             finding("DQ-006", "99")], columns=names)
    baseline = pd.DataFrame([finding("DQ-008", "7")], columns=names)  # was flagged before any damage
    scored, summary = score.score(ledger, findings, baseline)
    assert scored.caught.tolist() == [True, False, False]
    assert summary["caught"] == 1 and summary["false_alarms"] == 1


# -- the injector and the rules against the real extract -----------------------
@needs_data
def test_rules_only_name_columns_that_exist(damaged):
    con, _ = damaged
    for rule in RULES:
        columns = {r[0] for r in con.execute(f"DESCRIBE dirty.{rule.table}").fetchall()}
        assert set(rule.fields) - {"record"} <= columns, rule.id


@needs_data
def test_same_seed_damages_the_same_records(damaged):
    _, ledger = damaged
    con, again = injected_copy()
    con.close()
    pd.testing.assert_frame_equal(ledger, again)
    con, other = injected_copy(seed=SEED + 1)
    con.close()
    assert not ledger.record_key.equals(other.record_key)


@needs_data
def test_every_ledger_entry_really_changed_the_data(damaged):
    con, ledger = damaged
    assert ledger.error_id.is_unique and len(ledger) > 200
    for e in ledger.itertuples():
        after = rows(con, e.table_name, "dirty", e.record_key)
        before = rows(con, e.table_name, "source.erp", e.record_key)
        label = f"{e.error_id} {e.error_type}"
        if e.error_type == "duplicate_stock_row":
            assert len(after) == len(before) + 1, label
        elif not before:  # a new record, or one moved to a key that did not exist
            assert after, label
        else:
            assert len(after) == len(before) == 1, label
            assert after[0][e.field] != before[0][e.field], label


@needs_data
def test_detection_meets_the_target_with_no_false_alarms(damaged):
    con, ledger = damaged
    scored, summary = score.score(ledger, dq.run(con, "dirty"), dq.run(con, "source.erp"))
    assert summary["detection_pct"] >= 80                      # objective O2
    assert summary["detectable_caught_pct"] == 100
    assert summary["false_alarms"] == 0
    assert not scored[scored.expected == "undetectable"].caught.all()
