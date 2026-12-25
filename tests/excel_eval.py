"""Calculate a workbook's formulas without a spreadsheet application."""
from __future__ import annotations

import warnings

import formulas


def evaluate(path: str) -> dict[tuple[str, str], object]:
    """Return {(SHEET NAME upper case, cell): value} for every formula cell."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = formulas.ExcelModel().loads(path).finish()
        solution = model.calculate()
    values: dict[tuple[str, str], object] = {}
    for key, ranges in solution.items():
        text = str(key)
        if "!" not in text:
            continue
        sheet, cell = text.rsplit("!", 1)
        if ":" in cell:
            continue
        sheet = sheet.strip("'").split("]")[-1].upper()
        value = ranges.value[0][0] if hasattr(ranges, "value") else ranges
        values[(sheet, cell)] = value
    return values


EXCEL_ERRORS = {"#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A", "#SPILL!", "#CALC!"}


def errors(values: dict) -> list[tuple[str, str, str]]:
    return [(s, c, str(v)) for (s, c), v in values.items() if str(v) in EXCEL_ERRORS]
