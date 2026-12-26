"""The SQL analysis answers its questions, and the claims it prints are true of the warehouse."""
from __future__ import annotations

import pytest

from pipeline import analysis
from pipeline.config import WAREHOUSE_DB, connect


@pytest.fixture(scope="module")
def con():
    if not WAREHOUSE_DB.exists():
        pytest.skip("the warehouse is not built")
    connection = connect(WAREHOUSE_DB, read_only=True)
    yield connection
    connection.close()


@pytest.fixture(scope="module")
def results(con):
    return analysis.run_all(con)


def test_every_query_says_what_it_asks():
    queries = analysis.queries()
    assert queries.keys() == analysis.FINDINGS.keys()
    for name, sql in queries.items():
        assert analysis.header(sql, "Title") and analysis.header(sql, "Skills"), name


def test_every_query_returns_rows_and_a_sentence(results):
    for name, rows in results.items():
        assert len(rows), name
        assert analysis.FINDINGS[name](rows).endswith("."), name


def test_abc_classes_cover_every_product_sold_once(con, results):
    rows = results["01_abc_xyz_products"]
    sold = con.execute("""
        SELECT count(DISTINCT material_id) FROM mfg_marts.fct_sales_order_line
        WHERE date_trunc('month', order_date) BETWEEN
            (SELECT max(month) - INTERVAL 11 MONTH FROM mfg_marts.mart_monthly_sales WHERE channel = 'Reseller')
            AND (SELECT max(month) FROM mfg_marts.mart_monthly_sales WHERE channel = 'Reseller')""").fetchone()[0]
    assert rows.products.sum() == sold
    assert (rows.steady_x + rows.uneven_y + rows.erratic_z == rows.products).all()
    assert rows.revenue_pct.sum() == pytest.approx(100, abs=0.2)


def test_months_have_no_gaps_so_twelve_back_is_a_year_back(con):
    present, span = con.execute("""
        SELECT count(DISTINCT month), date_diff('month', min(month), max(month)) + 1
        FROM mfg_marts.mart_monthly_sales""").fetchone()
    assert present == span


def test_the_part_count_check_flags_only_planted_errors(results):
    """The README quotes this. If a data change breaks it, the sentence has to be looked at again."""
    score = analysis.part_count_score(results["07_part_counts_to_check"])
    assert score["found"] == score["flagged"] == score["planted_in_force"] > 0
    assert score["caught_by_rules"] == 0


def test_the_part_count_check_holds_on_errors_it_was_not_written_against():
    if not WAREHOUSE_DB.exists():
        pytest.skip("the legacy data is not built")
    blind = analysis.part_count_blind_test()
    assert blind["planted"] > 100
    assert blind["found"] >= 0.9 * blind["planted"]
    assert blind["undamaged"] == 0
