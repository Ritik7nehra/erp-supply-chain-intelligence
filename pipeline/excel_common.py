"""Small shared styling helpers for the Excel outputs."""
from __future__ import annotations

from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

FONT = "Arial"
HEADER_FILL = PatternFill("solid", fgColor="1F3A5F")
INPUT_FILL = PatternFill("solid", fgColor="FFF2B3")


def font(**kwargs) -> Font:
    return Font(name=FONT, size=kwargs.pop("size", 10), **kwargs)


def write_table(ws, headers, rows, top=1, formats=None, widths=None):
    """Write a header row and data rows. Returns the number of the last row."""
    for col, title in enumerate(headers, start=1):
        cell = ws.cell(row=top, column=col, value=title)
        cell.font = font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    last = top
    for r, row in enumerate(rows, start=top + 1):
        for col, value in enumerate(row, start=1):
            cell = ws.cell(row=r, column=col, value=value)
            cell.font = font()
            if formats and formats.get(headers[col - 1]):
                cell.number_format = formats[headers[col - 1]]
        last = r
    for col, title in enumerate(headers, start=1):
        letter = get_column_letter(col)
        if widths and title in widths:
            ws.column_dimensions[letter].width = widths[title]
        else:
            longest = max([len(str(title))] + [len(str(r[col - 1])) for r in rows[:200]
                                                if not str(r[col - 1]).startswith("=")])
            ws.column_dimensions[letter].width = min(max(longest + 2, 11), 46)
    return last


def note(ws, cell: str, text: str, **style) -> None:
    ws[cell] = text
    ws[cell].font = font(**style)
