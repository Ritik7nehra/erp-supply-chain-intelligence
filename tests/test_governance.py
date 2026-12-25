"""Data inventory and quality scorecard (FR-14)."""
from __future__ import annotations

import pandas as pd
import pytest

from pipeline import governance
from pipeline.config import OUTPUTS, WAREHOUSE_DB, connect

FOLDER = OUTPUTS / "governance"
needs_run = pytest.mark.skipif(not (FOLDER / "data_inventory.csv").exists() or not WAREHOUSE_DB.exists(),
                               reason="run `python -m pipeline.governance` first")


def inventory() -> pd.DataFrame:
    return pd.read_csv(FOLDER / "data_inventory.csv")


def test_an_unknown_table_stops_the_inventory():
    with pytest.raises(KeyError):
        governance.domain_of("a_new_table_nobody_owns")


def test_a_big_clean_table_cannot_hide_a_failing_check():
    checks = pd.DataFrame({"domain": ["Sales", "Sales"], "stage": ["current", "current"],
                           "check": ["big and clean", "small and bad"], "records": [1_000_000, 10],
                           "failed": [0, 5]})
    checks["pass_pct"] = 100 * (1 - checks.failed / checks.records)
    summary = governance.summarise(checks).iloc[0]
    assert summary.score_pct == 75 and summary.weakest_check == "small and bad"


@needs_run
def test_every_asset_has_an_owner_and_a_classification():
    assets = inventory()
    assert assets.asset.is_unique
    assert assets.owner.notna().all()
    assert set(assets.classification) <= {"Public", "Internal", "Confidential", "Restricted"}


@needs_run
def test_every_warehouse_table_is_listed():
    con = connect(WAREHOUSE_DB, read_only=True)
    tables = con.execute("SELECT table_schema || '.' || table_name FROM information_schema.tables "
                         "WHERE table_schema <> 'main'").fetchall()
    con.close()
    listed = set(inventory().asset)
    assert not [t for (t,) in tables if f"warehouse.{t}" not in listed]


@needs_run
def test_personal_identifiers_stop_before_the_warehouse():
    restricted = set(inventory().query("classification == 'Restricted'").asset)
    assert restricted == {"legacy.erp.customer", "target.mock3.KNA1", "outputs/load_files/mock3"}


@needs_run
def test_scores_are_percentages_and_cleansing_never_makes_a_domain_worse():
    scores = pd.read_csv(FOLDER / "quality_scorecard.csv")
    assert scores.score_pct.between(0, 100).all() and scores.weakest_pct.between(0, 100).all()
    wide = scores.pivot(index="domain", columns="stage", values="score_pct").dropna(
        subset=["as extracted", "after cleansing and stewardship"])
    assert len(wide) >= 6
    assert (wide["after cleansing and stewardship"] >= wide["as extracted"]).all()
