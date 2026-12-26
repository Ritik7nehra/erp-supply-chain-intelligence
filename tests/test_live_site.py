"""The committed site is whole, current and holds nothing it should not."""
from __future__ import annotations

import json
import os
import re

import duckdb
import pandas as pd
import pytest

from pipeline import live_site
from pipeline.config import LEGACY_DB, OUTPUTS, ROOT

SITE = live_site.SITE
pytestmark = pytest.mark.skipif(not SITE.exists(), reason="run `python -m pipeline.live_site` first")


def pages():
    return sorted(SITE.rglob("index.html"))


def data(name: str):
    text = (SITE / "assets" / f"data-{name}.js").read_text()
    return json.loads(text.removeprefix("window.DATA = ").removesuffix(";\n"))


def test_every_page_is_there_with_the_bar():
    folders = [folder for folder, _, _ in live_site.PAGES.values()] + ["dashboard", "sorter"]
    assert {p.parent.relative_to(SITE).as_posix().strip(".") for p in pages()} == set(folders)
    for page in pages():
        assert page.read_text().count("assets/bar.js") == 1, page


def test_every_local_file_a_page_asks_for_exists():
    for page in pages():
        # The dashboard carries its data inline; only real tags are read.
        markup = re.sub(r"<script(?![^>]*\ssrc=)[^>]*>.*?</script>", "", page.read_text(), flags=re.S)
        for target in re.findall(r'<(?:script|link)[^>]*?(?:src|href)="([^"]+)"', markup):
            assert (page.parent / target).exists(), f"{page.relative_to(SITE)} asks for {target}"


def test_copied_files_match_their_sources():
    """Fails when a source changed and the site was not rebuilt."""
    for source in live_site.SOURCES.glob("*.js"):
        assert (live_site.ASSETS / source.name).read_text() == source.read_text(), source.name
    charts = ROOT / "dashboards" / "src"
    assert (live_site.ASSETS / "site.css").read_text() == (
        (charts / "style.css").read_text() + (live_site.SOURCES / "site.css").read_text())
    assert (live_site.ASSETS / "bar.css").read_text() == (live_site.SOURCES / "bar.css").read_text()
    assert (live_site.ASSETS / "edi-lib.js").read_text() == live_site.edi_library()


# `make check` asks this before it rebuilds the pages from the warehouse, and not again afterwards:
# the question is whether the committed site matches the committed pages.
@pytest.mark.skipif("SCIP_REBUILT" in os.environ, reason="checked by `make check` before the rebuild")
def test_dashboard_and_sorter_are_the_current_ones():
    for name, source in (("dashboard", "dashboards/supply_chain_dashboard.html"), ("sorter", "triage/web/index.html")):
        built = (SITE / name / "index.html").read_text()
        assert built == live_site.with_bar((ROOT / source).read_text(), name), f"{name} is out of date"


def test_a_failed_build_leaves_the_last_site_in_place(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("the last good build")
    monkeypatch.setattr(live_site, "SITE", tmp_path)

    def missing_input():
        raise FileNotFoundError("forecast_holdout.parquet")

    monkeypatch.setattr(live_site, "DATA", {"home": missing_input})
    with pytest.raises(FileNotFoundError):
        live_site.build()
    assert (tmp_path / "index.html").read_text() == "the last good build"


def test_the_dashboard_was_built_from_the_current_code():
    built = (ROOT / "dashboards" / "supply_chain_dashboard.html").read_text()
    for name in ("style.css", "charts.js", "app.js"):
        assert (ROOT / "dashboards" / "src" / name).read_text() in built, f"run `make extras`: {name} changed"


def test_forecast_totals_match_the_pipeline():
    found = data("forecast")
    daily = pd.read_csv(OUTPUTS / "forecast" / "daily_total.csv").set_index("date")
    ahead = found["dates"][found["history"]:]
    for i, date in enumerate(ahead):
        actual = sum(s["actual"][found["history"] + i] for s in found["series"])
        forecast = sum(s["forecast"][i] for s in found["series"])
        assert actual == pytest.approx(daily.actual[date], abs=0.5)
        assert forecast == pytest.approx(daily.forecast[date], rel=1e-4)


def test_only_the_worked_example_names_a_walmart_item():
    example = json.loads((OUTPUTS / "allocation" / "example.json").read_text())["item_id"]
    for path in SITE.rglob("*"):
        if path.is_file():
            items = set(re.findall(r"\b(?:FOODS|HOBBIES|HOUSEHOLD)_\d_\d{3}\b", path.read_text()))
            assert items <= {example}, f"{path.relative_to(SITE)}: {sorted(items)[:5]}"


@pytest.mark.skipif(not LEGACY_DB.exists(), reason="run the pipeline first")
def test_no_individual_customer_is_named_on_the_site():
    """NFR-03, for the site: names are looked for wherever the pages hold a text value."""
    con = duckdb.connect(str(LEGACY_DB), read_only=True)
    people = con.execute("SELECT name, account_no FROM erp.customer WHERE customer_type = 'PERSON'").fetchall()
    shared = {row[0] for row in con.execute("SELECT name FROM erp.customer WHERE customer_type <> 'PERSON' "
                                            "UNION SELECT name FROM erp.vendor").fetchall()}
    con.close()
    names = {name for name, _ in people} - shared
    accounts = {account for _, account in people}
    for path in SITE.rglob("*"):
        if not path.is_file():
            continue
        text = path.read_text()
        assert not names & set(re.findall(r'"([^"\\\n]{3,80})"', text)), f"a person's name in {path.name}"
        assert not accounts & set(re.findall(r"[A-Z]+\d+", text)), f"an account number in {path.name}"
