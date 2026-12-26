"""Rules the warehouse layer keeps: marts build on staging, and every mart column is explained."""
from __future__ import annotations

import re

import pytest

from pipeline import data_dictionary
from pipeline.config import ROOT, WAREHOUSE_DB, connect

MARTS = ROOT / "dbt" / "models" / "marts"


def test_marts_never_read_a_source_table_directly():
    direct = [path.name for path in sorted(MARTS.rglob("*.sql")) if re.search(r"\bsource\s*\(", path.read_text())]
    assert not direct, "read these through a staging model"


def test_every_mart_model_is_described():
    for area in data_dictionary.AREAS:
        listed = {model["name"] for model in data_dictionary.described(area)}
        assert listed == {path.stem for path in (MARTS / area).glob("*.sql")}
        for model in data_dictionary.described(area):
            assert model.get("description"), model["name"]
            for column in model["columns"]:
                assert column.get("description"), f"{model['name']}.{column['name']}"


@pytest.mark.skipif(not WAREHOUSE_DB.exists(), reason="run the pipeline first")
def test_every_column_in_the_warehouse_is_described():
    con = connect(WAREHOUSE_DB, read_only=True)
    for area, (schema, _) in data_dictionary.AREAS.items():
        for model in data_dictionary.described(area):
            built = [row[0] for row in con.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = ? AND table_name = ?",
                [schema, model["name"]]).fetchall()]
            assert sorted(built) == sorted(column["name"] for column in model["columns"]), model["name"]
    con.close()


def test_the_data_dictionary_lists_every_mart_column():
    page = data_dictionary.TARGET.read_text()
    for area, (schema, _) in data_dictionary.AREAS.items():
        for model in data_dictionary.described(area):
            assert f"### {schema}.{model['name']}\n" in page
            section = page.split(f"### {schema}.{model['name']}\n", 1)[1].split("\n### ", 1)[0]
            for column in model["columns"]:
                assert f"\n| {column['name']} | " in section, f"run `make extras`: {model['name']}.{column['name']}"
