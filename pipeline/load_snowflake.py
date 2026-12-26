"""Run the warehouse on Snowflake and check it gives the same answers.

1. Export the raw tables from the local warehouse (personal data already masked).
2. Upload them to Snowflake.
3. Run the same dbt project there.
4. Compare every mart with the local one, column by column.

    python -m pipeline.load_snowflake            # needs `make snowflake-setup` first
    python -m pipeline.load_snowflake --dry-run  # export and print the SQL; no account needed
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import subprocess
import tempfile
from pathlib import Path

from . import snowflake_setup as setup
from .config import OUTPUTS, ROOT, WAREHOUSE_DB, connect, scalar

RAW_SCHEMAS = ("raw_mfg", "raw_retail")
MART_SCHEMAS = ("mfg_marts", "retail_marts")
NUMERIC = ("BIGINT", "HUGEINT", "INTEGER", "SMALLINT", "TINYINT", "DOUBLE", "FLOAT", "DECIMAL")
TYPES = {
    "BIGINT": "NUMBER(38,0)", "HUGEINT": "NUMBER(38,0)", "INTEGER": "NUMBER(38,0)",
    "SMALLINT": "NUMBER(38,0)", "TINYINT": "NUMBER(38,0)", "DOUBLE": "FLOAT", "FLOAT": "FLOAT",
    "VARCHAR": "VARCHAR", "BOOLEAN": "BOOLEAN", "DATE": "DATE", "TIMESTAMP": "TIMESTAMP_NTZ",
}


def snowflake_type(duck_type: str) -> str:
    if duck_type.startswith("DECIMAL("):
        return "NUMBER" + duck_type.removeprefix("DECIMAL")
    return TYPES[duck_type]  # an unknown type should stop the load, not be guessed


def columns(con, schema: str, table: str) -> list[tuple[str, str]]:
    return con.execute(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = ? AND table_name = ? ORDER BY ordinal_position", [schema, table]).fetchall()


def tables(con, schema: str) -> list[str]:
    return [r[0] for r in con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = ? ORDER BY 1",
        [schema]).fetchall()]


def create_sql(schema: str, table: str, cols: list[tuple[str, str]]) -> str:
    body = ", ".join(f"{name} {snowflake_type(kind)}" for name, kind in cols)
    return f"CREATE OR REPLACE TABLE {schema}.{table} ({body})"


def load_statements(schema: str, table: str, path: Path) -> list[str]:
    return [
        f"PUT 'file://{path}' @{schema}.%{table} AUTO_COMPRESS=FALSE OVERWRITE=TRUE",
        f"COPY INTO {schema}.{table} FROM @{schema}.%{table} "
        "FILE_FORMAT=(TYPE=PARQUET USE_LOGICAL_TYPE=TRUE) "
        "MATCH_BY_COLUMN_NAME=CASE_INSENSITIVE PURGE=TRUE",
    ]


def measures(con, schema: str, table: str, cols: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Aggregates that would move if a join, a cast or a NULL rule differed."""
    found = [("rows", "count(*)")]
    for name, kind in cols:
        found.append((f"{name}: filled", f"count({name})"))
        if kind.startswith(NUMERIC):
            found.append((f"{name}: total", f"sum(cast({name} as double))"))
        elif kind == "BOOLEAN":
            found.append((f"{name}: true", f"sum(case when {name} then 1 else 0 end)"))
        elif kind == "VARCHAR":
            found.append((f"{name}: distinct", f"count(distinct {name})"))
            found.append((f"{name}: characters", f"sum(length({name}))"))
        elif kind == "DATE":
            found.append((f"{name}: earliest", f"min({name})"))
            found.append((f"{name}: latest", f"max({name})"))
    return found


def same(local, remote) -> bool:
    if local is None or remote is None:
        return local is None and remote is None
    try:
        return math.isclose(float(local), float(remote), rel_tol=1e-9, abs_tol=1e-9)
    except (TypeError, ValueError):
        return str(local) == str(remote)


def export(con, folder: Path) -> list[tuple[str, str, list, Path, int]]:
    out = []
    for schema in RAW_SCHEMAS:
        for table in tables(con, schema):
            path = folder / f"{schema}.{table}.parquet"
            con.execute(f"COPY (SELECT * FROM {schema}.{table}) TO '{path}' (FORMAT parquet, COMPRESSION snappy)")
            out.append((schema, table, columns(con, schema, table), path,
                        scalar(con, f"SELECT count(*) FROM {schema}.{table}")))
    return out


def upload(cursor, exported) -> None:
    for schema in RAW_SCHEMAS:
        cursor.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    for schema, table, cols, path, rows in exported:
        cursor.execute(create_sql(schema, table, cols))
        for statement in load_statements(schema, table, path):
            cursor.execute(statement)
        loaded = cursor.execute(f"SELECT count(*) FROM {schema}.{table}").fetchone()[0]
        if loaded != rows:
            raise SystemExit(f"{schema}.{table}: sent {rows:,} rows, Snowflake holds {loaded:,}")
        print(f"  {schema + '.' + table:40s}{rows:>12,}", flush=True)


def dbt_build(account: str) -> None:
    env = os.environ | {"SNOWFLAKE_ACCOUNT": account, "SNOWFLAKE_PRIVATE_KEY_PATH": str(setup.KEY_FILE),
                        "DBT_PROFILES_DIR": "."}
    # Its own target folder, so the local run's artefacts are not overwritten.
    # The raw tables were just replaced, so the incremental model is rebuilt from them too.
    subprocess.run([str(ROOT / ".venv" / "bin" / "dbt"), "build", "--full-refresh", "--target", "snowflake",
                    "--target-path", "target/snowflake"], cwd=ROOT / "dbt", env=env, check=True)


def compare(local, cursor) -> list[dict]:
    results = []
    for schema in MART_SCHEMAS:
        for table in tables(local, schema):
            wanted = measures(local, schema, table, columns(local, schema, table))
            query = f"SELECT {', '.join(sql for _, sql in wanted)} FROM {schema}.{table}"
            here = local.execute(query).fetchall()[0]
            there = cursor.execute(query).fetchone()
            results += [{"table": f"{schema}.{table}", "measure": label, "local": a, "snowflake": b,
                         "match": same(a, b)} for (label, _), a, b in zip(wanted, here, there)]
    return results


def connect_snowflake():
    import snowflake.connector

    if not (setup.KEY_FILE.exists() and setup.ACCOUNT_FILE.exists()):
        raise SystemExit("Not set up yet. Run `make snowflake-setup` first.")
    account = setup.ACCOUNT_FILE.read_text().strip()
    connection = snowflake.connector.connect(
        account=account, user=setup.USER, private_key_file=str(setup.KEY_FILE), role=setup.ROLE,
        warehouse=setup.WAREHOUSE, database=setup.DATABASE)
    return account, connection


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="export and print SQL without connecting")
    parser.add_argument("--compare-only", action="store_true", help="skip the upload and the dbt run")
    args = parser.parse_args()

    if not WAREHOUSE_DB.exists():
        raise SystemExit("No local warehouse yet. Run `make all` first.")
    local = connect(WAREHOUSE_DB, read_only=True)

    with tempfile.TemporaryDirectory() as folder:
        if args.dry_run:
            exported = export(local, Path(folder))
            for schema, table, cols, _path, _rows in exported:
                sql = create_sql(schema, table, cols)
                print(sql if len(sql) < 200 else f"{sql[:180]}... ({len(cols)} columns)")
            total = sum(p.stat().st_size for *_, p, _ in exported)
            print(f"{len(exported)} tables, {sum(e[4] for e in exported):,} rows, "
                  f"{total / 1e6:.0f} MB to upload. Nothing was sent.")
            return

        account, connection = connect_snowflake()
        with connection, connection.cursor() as cursor:
            if not args.compare_only:
                print("Uploading raw tables")
                upload(cursor, export(local, Path(folder)))
                dbt_build(account)
            results = compare(local, cursor)

    path = OUTPUTS / "snowflake" / "comparison.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["table", "measure", "local", "snowflake", "match"])
        writer.writeheader()
        writer.writerows(results)
    wrong = [r for r in results if not r["match"]]
    print(f"\n{len(results) - len(wrong)} of {len(results)} measures match. Details: {path.relative_to(ROOT)}")
    for row in wrong[:20]:
        print(f"  {row['table']} {row['measure']}: local {row['local']}, Snowflake {row['snowflake']}")
    if wrong:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
