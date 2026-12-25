"""The Snowflake parts that can be checked without an account."""
import pytest

from pipeline import load_snowflake as load
from pipeline import snowflake_setup as setup
from pipeline.config import WAREHOUSE_DB, connect


@pytest.mark.parametrize("pasted, expected", [
    ("https://app.snowflake.com/abcdefg/xy12345/#/homepage", "abcdefg-xy12345"),
    ("app.snowflake.com/us-east-1/ab12345/worksheets", "ab12345.us-east-1"),
    ("https://app.snowflake.com/east-us-2.azure/ab12345/", "ab12345.east-us-2.azure"),
    ("https://abcdefg-xy12345.snowflakecomputing.com/console", "abcdefg-xy12345"),
    ("ABCDEFG.XY12345", "ABCDEFG-XY12345"),
    ("  abcdefg-xy12345 ", "abcdefg-xy12345"),
    ("xy12345.eu-west-1", "xy12345.eu-west-1"),
])
def test_account_identifier(pasted, expected):
    assert setup.account_identifier(pasted) == expected


@pytest.mark.parametrize("pasted", ["", "hello world", "https://app.snowflake.com/", "https://example.com/a/b"])
def test_account_identifier_rejects_nonsense(pasted):
    with pytest.raises(ValueError):
        setup.account_identifier(pasted)


def test_setup_sql_limits_the_service_user():
    sql = setup.setup_sql("MIIBabc+/=")
    assert "RSA_PUBLIC_KEY = 'MIIBabc+/='" in sql
    assert "TYPE = SERVICE" in sql
    assert "PASSWORD" not in sql.upper()
    grants = [line for line in sql.splitlines() if line.startswith("GRANT")]
    assert not any("TO ROLE ACCOUNTADMIN" in g or g.startswith("GRANT ROLE ACCOUNTADMIN") for g in grants)


def test_setup_sql_refuses_anything_but_a_key_body():
    with pytest.raises(ValueError):
        setup.setup_sql("x'; DROP DATABASE SCIP; --")


def test_every_raw_column_has_a_snowflake_type():
    con = connect(WAREHOUSE_DB, read_only=True)
    for schema in load.RAW_SCHEMAS:
        for table in load.tables(con, schema):
            sql = load.create_sql(schema, table, load.columns(con, schema, table))
            assert sql.startswith(f"CREATE OR REPLACE TABLE {schema}.{table} (")
    con.close()


def test_unknown_type_stops_the_load():
    with pytest.raises(KeyError):
        load.snowflake_type("STRUCT(a INTEGER)")


def test_comparison_tolerates_rounding_but_not_real_differences():
    assert load.same(1_000_000.0, 1_000_000.0000001)
    assert not load.same(1_000_000, 1_000_001)
    assert not load.same(None, 0)
