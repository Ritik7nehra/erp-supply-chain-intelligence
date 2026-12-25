"""Read the AdventureWorks CSV export into typed DuckDB tables (schema ``aw``).

Column names, types, delimiters and row terminators are all parsed from
Microsoft's own ``instawdb.sql`` so that nothing is retyped by hand.
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass

import pandas as pd

from .config import LEGACY_DB, RAW_AW, connect, scalar

# Data minimisation: nothing here is needed for supply chain work, and most of
# it is personal or sensitive. It is never read, so it cannot leak later.
EXCLUDED = {
    # credentials and payment cards
    "Password", "CreditCard", "PersonCreditCard",
    # human resources and staff performance
    "Employee", "EmployeeDepartmentHistory", "EmployeePayHistory", "Department", "Shift", "JobCandidate",
    "SalesPerson", "SalesPersonQuotaHistory", "SalesTerritoryHistory",
    # ways of contacting people
    "EmailAddress", "PersonPhone", "PhoneNumberType", "ContactType", "BusinessEntityContact",
    # binaries and free text of no use here
    "ProductPhoto", "Document", "Illustration", "ProductReview",
}

# Sensitive columns inside tables that are needed.
DROPPED_COLUMNS = {
    "Person": {"AdditionalContactInfo", "Demographics"},
    "Store": {"Demographics"},
    "SalesOrderHeader": {"CreditCardID", "CreditCardApprovalCode", "Comment"},
}

_TYPE_MAP = {
    "int": "BIGINT", "smallint": "BIGINT", "tinyint": "BIGINT", "bigint": "BIGINT",
    "money": "DECIMAL(19,4)", "smallmoney": "DECIMAL(19,4)",
    "datetime": "TIMESTAMP", "date": "DATE", "time": "VARCHAR",
    "bit": "BOOLEAN", "Flag": "BOOLEAN", "NameStyle": "BOOLEAN",
}


@dataclass
class TableSpec:
    schema: str
    name: str
    file: str
    field_sep: str
    row_sep: str
    columns: list[tuple[str, str]]  # (column name, DuckDB type)


def _unescape(raw: str) -> str:
    return {"\\t": "\t", "\\n": "\n", "0x0a": "\n", "&|\\n": "&|\n"}.get(raw, raw)


def _parse_columns(body: str) -> list[tuple[str, str]]:
    cols: list[tuple[str, str]] = []
    for line in body.splitlines():
        line = line.strip()
        m = re.match(r"^\[(\w+)\]\s+(.*)$", line)
        if not m:
            continue
        name, rest = m.group(1), m.group(2)
        if rest.upper().startswith("AS "):  # computed column, present in the CSV
            cols.append((name, "VARCHAR"))
            continue
        tm = re.match(r"^\[?(\w+)\]?(\(([\d, ]+|max)\))?", rest)
        sql_type, args = tm.group(1), tm.group(3)
        if sql_type == "decimal":
            duck = f"DECIMAL({args.replace(' ', '')})"
        else:
            duck = _TYPE_MAP.get(sql_type, "VARCHAR")
        cols.append((name, duck))
    return cols


def read_specs() -> list[TableSpec]:
    sql = (RAW_AW / "instawdb.sql").read_text(encoding="utf-8", errors="replace")
    columns: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for m in re.finditer(r"CREATE TABLE \[(\w+)\]\.\[(\w+)\]\s*\((.*?)\n\s*\)\s*(?:ON|;)", sql, re.S):
        columns[(m.group(1), m.group(2))] = _parse_columns(m.group(3))

    specs = []
    pattern = (r"BULK INSERT \[(\w+)\]\.\[(\w+)\] FROM "
               r"'\$\(SqlSamplesSourceDataPath\)([\w.]+)'\s*WITH \((.*?)\)\s*;")
    for m in re.finditer(pattern, sql, re.S):
        schema, name, file, options = m.groups()
        if name in EXCLUDED:
            continue
        field_sep = re.search(r"FIELDTERMINATOR\s*=\s*'([^']+)'", options).group(1)
        row_sep = re.search(r"ROWTERMINATOR\s*=\s*'([^']+)'", options).group(1)
        specs.append(TableSpec(schema, name, file, _unescape(field_sep),
                               _unescape(row_sep), columns[(schema, name)]))
    return specs


def read_rows(spec: TableSpec) -> list[list[str | None]]:
    data = (RAW_AW / spec.file).read_bytes()
    encoding = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    text = data.decode(encoding, errors="replace").replace("\r\n", "\n")
    rows = []
    for number, line in enumerate(text.split(spec.row_sep), start=1):
        if not line.strip():
            continue
        fields = line.split(spec.field_sep)
        if len(fields) != len(spec.columns):
            raise ValueError(f"{spec.file} row {number}: {len(fields)} fields, "
                             f"expected {len(spec.columns)}")
        rows.append([f if f != "" else None for f in fields])
    return rows


def decode_point(hex_value: str | None) -> tuple[float | None, float | None]:
    """Decode a SQL Server ``geography`` point into (latitude, longitude).

    Layout: SRID (int32), version (byte), flags (byte), then the point. Flag 0x08
    marks a single point, which is the only shape AdventureWorks addresses use.
    """
    if not hex_value:
        return (None, None)
    raw = bytes.fromhex(hex_value)
    if len(raw) != 22 or not raw[5] & 0x08:
        return (None, None)
    lat, lon = struct.unpack_from("<dd", raw, 6)
    # The sample stores (0, 0) for many addresses. It is a placeholder in the
    # Gulf of Guinea, not a location, so it counts as missing.
    if lat == 0 and lon == 0:
        return (None, None)
    return (lat, lon)


def load() -> dict[str, int]:
    con = connect(LEGACY_DB)
    con.execute("DROP SCHEMA IF EXISTS aw CASCADE")  # nothing from an earlier, wider extract survives
    con.execute("CREATE SCHEMA aw")
    counts: dict[str, int] = {}
    for spec in read_specs():
        rows = read_rows(spec)
        names = [c for c, _ in spec.columns]
        frame = pd.DataFrame(rows, columns=names, dtype="object")
        dropped = DROPPED_COLUMNS.get(spec.name, set())
        kept = [(c, t) for c, t in spec.columns if c not in dropped]
        con.register("incoming", frame.drop(columns=list(dropped)))
        selects = []
        for col, duck in kept:
            if duck == "VARCHAR":
                selects.append(f'CAST("{col}" AS VARCHAR) AS "{col}"')
            else:
                selects.append(f'TRY_CAST("{col}" AS {duck}) AS "{col}"')
        con.execute(f'CREATE OR REPLACE TABLE aw."{spec.name}" AS SELECT {", ".join(selects)} FROM incoming')

        # A value that was present in the file but failed to cast is data loss.
        for col, duck in kept:
            if duck == "VARCHAR":
                continue
            lost = scalar(
                con, f'SELECT (SELECT count("{col}") FROM incoming) - (SELECT count("{col}") FROM aw."{spec.name}")'
            )
            if lost:
                raise ValueError(f"{spec.name}.{col}: {lost} values could not be read as {duck}")
        con.unregister("incoming")
        counts[spec.name] = len(rows)

    points = con.execute('SELECT AddressID, SpatialLocation FROM aw."Address"').fetchall()
    geo = pd.DataFrame(
        [(a, *decode_point(h)) for a, h in points], columns=["AddressID", "latitude", "longitude"]
    )
    con.register("geo", geo)
    con.execute('CREATE OR REPLACE TABLE aw."AddressGeo" AS SELECT * FROM geo')
    con.unregister("geo")
    con.close()
    return counts


if __name__ == "__main__":
    result = load()
    print(f"Loaded {len(result)} tables, {sum(result.values()):,} rows")
    for name, count in sorted(result.items()):
        print(f"  {name:40s}{count:>10,}")
