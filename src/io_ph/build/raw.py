"""The raw cell layer: every non-empty cell of every sheet of every source spreadsheet.

Why this layer exists
---------------------
Interpreting a spreadsheet means deciding which cells are codes, which are names and which
are numbers. Those decisions can be wrong, and some cells fit no category at all (a Lotus
macro note in the 1990 import file, a check column in the 2018 supply sheet). If the store
kept only the interpreted values, such cells would be lost without anyone noticing.

So the first thing the build does is copy every non-empty cell, exactly as stored, into one
long table. The stored non-empty values can be reconstructed; this is not a lossless workbook copy.
The interpretation (``parse.py``) then points back to these cells, and every raw cell of an
interpreted sheet receives a ``role`` that says how it was used.

How the cells are read
----------------------
Each format is read with a library that reports the type the file stores for each cell:
openpyxl for ``.xlsx`` files and xlrd for ``.xls`` files. Nothing here passes through
``pandas.read_excel``, because pandas decides one type for each column of a sheet. In a
column that holds the text code "001" above numbers, pandas converts "001" to the number
1.0, which loses the leading zeros; and pandas reads a cell that holds an Excel error value
such as ``#REF!`` as a missing value, so the cell disappears. An earlier version of this
layer was read through pandas: 1,175 code cells were stored as numbers and 10 error cells
were missing (``docs/reports/04-integrity-review.md``, follow-up section).

The interpretation (``parse.py``) and the classification readers (``registers.py``) read
the same cells, as a grid made by :func:`sheet_grid`. So every layer of the store sees
the same values, and a value can only be a cell that is in this layer.

What "exactly as stored" means here
-----------------------------------
Each cell has a ``value_type``:

* ``number``  a number, kept as a 64-bit float in ``number`` (Excel stores numbers this way).
* ``text``    text as written in ``text``, including leading zeros and leading or trailing
  spaces. An empty string is not content and is skipped.
* ``error``   an Excel error value such as ``#REF!`` or ``#VALUE!``, kept as its text.
* ``bool``    TRUE or FALSE, kept as 1.0 or 0.0 in ``number`` and as "True" or "False" in ``text``.
* ``date``    a number shown with a date format, kept as its Excel serial number in ``number``
  and as an ISO date in ``text``.

The current files hold numbers, text and some error values (``#REF!`` below the 2000
240-sector transaction table; ``#VALUE!`` in the value-added rows of one column of the 2018
240-industry coefficient table); they hold no booleans and no dates. No file has hidden
rows, hidden columns or hidden sheets.

Formulas and comments are not kept, only the value of each cell. The ``.xlsx`` files have
no formulas and no comments. Several ``.xls`` files have formulas (the 1990 domestic use,
import and make files and most 1994 files, mainly totals): the file stores each formula
together with its result, the readers return that result, and the result is what this
layer keeps. The 1994 11-sector coefficient file holds two cell comments ("Formula failed
to convert", cells D72 and D73). Formatting (fonts, colours, column widths) is not kept.
Merged-cell ranges are kept in a separate table because they carry meaning in the 2018
classification file.

``tests/test_raw_fidelity.py`` reads every file a second time, with readers that share no
code with the readers here, and compares every cell with this layer.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from .specs import CLASSIFICATION_FILES, NOT_INTERPRETED, SPECS

#: Spreadsheet formats the build reads cell by cell.
SPREADSHEET_EXT = {".xls", ".xlsx"}


def relpath(path: Path, root: Path) -> str:
    """Path relative to the raw folder, with forward slashes (stable across systems)."""
    return path.relative_to(root).as_posix()


def file_manifest(raw_root: Path) -> pd.DataFrame:
    """One row per source file: size, checksum and what the build does with it.

    The checksum (MD5) lets a user confirm that a file in the repository is the same file
    PSA published, and lets the build notice if a raw file was changed by accident.
    """
    interpreted = {s.path for s in SPECS}
    rows = []
    for p in sorted(raw_root.rglob("*")):
        # Skip Excel lock files and the repository's own notes (README.md is not a PSA file).
        if not p.is_file() or p.name.startswith("~$") or p.name.lower() in ("readme.md", ".gitkeep"):
            continue
        rp = relpath(p, raw_root)
        if rp in interpreted:
            use = "table"
            note = "; ".join(s.table_id for s in SPECS if s.path == rp)
        elif rp in CLASSIFICATION_FILES:
            use, note = "classification", CLASSIFICATION_FILES[rp]
        elif rp in NOT_INTERPRETED:
            use, note = "kept, not interpreted", NOT_INTERPRETED[rp]
        else:
            use, note = "unknown", "Not listed in specs.py"
        rows.append({
            "file": rp,
            "year": int(rp.split("/")[0]) if rp.split("/")[0].isdigit() else None,
            "bytes": p.stat().st_size,
            "md5": hashlib.md5(p.read_bytes()).hexdigest(),
            "format": p.suffix.lower().lstrip("."),
            "use": use,
            "note": note,
        })
    return pd.DataFrame(rows)


#: Columns of the per-sheet cell tables returned by :func:`read_cells`.
CELL_COLUMNS = ["row", "col", "value_type", "number", "text"]


def _cell_frame(cells: list[tuple]) -> pd.DataFrame:
    """Cell records (row, col, value_type, number, text) as a data frame."""
    df = pd.DataFrame(cells, columns=CELL_COLUMNS)
    df["number"] = df["number"].astype(float)
    return df


def _read_xlsx(path: Path) -> list[tuple[int, str, pd.DataFrame]]:
    """Cells of an ``.xlsx`` workbook, read with openpyxl.

    openpyxl reports the type that the file stores for each cell (``data_type``): ``n``
    number, ``s`` text, ``e`` error, ``b`` boolean, ``d`` date (a number with a date format).
    ``data_only=True`` returns the stored result of a formula (the ``.xlsx`` files have none).
    """
    import openpyxl
    from openpyxl.utils.datetime import to_excel

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        sheets = []
        for si, ws in enumerate(wb.worksheets):
            # Read-only mode trusts the used range written in the file. Forget it, so that
            # a wrong range in the file cannot hide cells.
            ws.reset_dimensions()
            cells = []
            for row in ws.iter_rows():
                for c in row:
                    v = c.value
                    if v is None:
                        continue
                    t = c.data_type
                    if t == "n":
                        cells.append((c.row, c.column, "number", float(v), None))
                    elif t == "s":
                        if v != "":
                            cells.append((c.row, c.column, "text", np.nan, str(v)))
                    elif t == "e":
                        cells.append((c.row, c.column, "error", np.nan, str(v)))
                    elif t == "b":
                        cells.append((c.row, c.column, "bool", float(v), str(bool(v))))
                    elif t == "d":
                        try:
                            serial = float(to_excel(v, wb.epoch))
                        except (TypeError, ValueError):
                            serial = np.nan
                        cells.append((c.row, c.column, "date", serial, v.isoformat()))
                    else:
                        raise ValueError(f"{path.name}, sheet {ws.title!r}, cell {c.coordinate}: "
                                         f"unexpected cell type {t!r}")
            sheets.append((si, ws.title, _cell_frame(cells)))
        return sheets
    finally:
        wb.close()


def _read_xls(path: Path) -> list[tuple[int, str, pd.DataFrame]]:
    """Cells of an ``.xls`` workbook, read with xlrd.

    xlrd reports the stored type of each cell: number, text, error (as a code, turned into
    its text with ``xlrd.error_text_from_code``), boolean and date.
    """
    import xlrd

    wb = xlrd.open_workbook(path, on_demand=True)
    try:
        sheets = []
        for si in range(wb.nsheets):
            sh = wb.sheet_by_index(si)
            cells = []
            for r in range(sh.nrows):
                for c, (t, v) in enumerate(zip(sh.row_types(r), sh.row_values(r))):
                    if t in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                        continue
                    if t == xlrd.XL_CELL_NUMBER:
                        cells.append((r + 1, c + 1, "number", float(v), None))
                    elif t == xlrd.XL_CELL_TEXT:
                        if v != "":
                            cells.append((r + 1, c + 1, "text", np.nan, v))
                    elif t == xlrd.XL_CELL_ERROR:
                        cells.append((r + 1, c + 1, "error", np.nan,
                                      xlrd.error_text_from_code.get(v, f"#ERROR {v}")))
                    elif t == xlrd.XL_CELL_BOOLEAN:
                        cells.append((r + 1, c + 1, "bool", float(v), str(bool(v))))
                    elif t == xlrd.XL_CELL_DATE:
                        try:
                            iso = xlrd.xldate_as_datetime(v, wb.datemode).isoformat()
                        except (ValueError, OverflowError):
                            iso = None
                        cells.append((r + 1, c + 1, "date", float(v), iso))
                    else:
                        raise ValueError(f"{path.name}, sheet {sh.name!r}, row {r + 1}, column {c + 1}: "
                                         f"unexpected cell type {t!r}")
            sheets.append((si, sh.name, _cell_frame(cells)))
            wb.unload_sheet(si)
        return sheets
    finally:
        wb.release_resources()


def read_cells(path: Path) -> list[tuple[int, str, pd.DataFrame]]:
    """Every non-empty cell of every sheet of one workbook, with the type the file stores.

    Returns one ``(sheet_index, sheet_name, cells)`` per sheet, in workbook order, where
    ``cells`` has the columns ``row``, ``col`` (both 1-based, as in Excel), ``value_type``,
    ``number`` and ``text`` described at the top of this module.

    Works for: the PSA files, whose cells are numbers, text and a few error values; the text
    code "001" comes back as the text "001" and ``#REF!`` as an error cell.
    Fails for: formats other than ``.xls`` and ``.xlsx`` (``ValueError``). For a formula, only
    its stored result is kept, not the formula itself (several ``.xls`` files have formulas,
    mainly totals).
    """
    ext = path.suffix.lower()
    if ext == ".xlsx":
        return _read_xlsx(path)
    if ext == ".xls":
        return _read_xls(path)
    raise ValueError(f"{path.name}: not an .xls or .xlsx file")


def sheet_grid(cells: pd.DataFrame) -> pd.DataFrame:
    """The cells of one sheet as a grid without headers (row 0 is the first row of the sheet).

    This is the form the interpretation reads. A number cell holds its float; every other
    cell holds its stored text (an error value as "#REF!", a date as its ISO text); an empty
    cell holds ``None``. The grid has no column types, so nothing is converted: the text code
    "001" stays "001", and the text "NA" stays "NA" instead of becoming a missing value.
    """
    if cells.empty:
        return pd.DataFrame(dtype=object)
    nr, nc = int(cells["row"].max()), int(cells["col"].max())
    grid = np.full((nr, nc), None, dtype=object)
    is_num = cells["value_type"].to_numpy() == "number"
    vals = np.where(is_num, cells["number"].to_numpy(dtype=object), cells["text"].to_numpy(dtype=object))
    grid[cells["row"].to_numpy() - 1, cells["col"].to_numpy() - 1] = vals
    return pd.DataFrame(grid)


def read_sheet_grid(path: Path, sheet: int | str = 0) -> pd.DataFrame:
    """One sheet of a workbook as a grid (:func:`sheet_grid`), by sheet index or sheet name."""
    for si, name, cells in read_cells(path):
        if (isinstance(sheet, int) and si == sheet) or name == sheet:
            return sheet_grid(cells)
    raise ValueError(f"{path.name}: no sheet {sheet!r}")


def raw_cells(raw_root: Path) -> pd.DataFrame:
    """Every non-empty cell of every sheet of every spreadsheet under ``raw_root``.

    Columns: ``file``, ``sheet_index``, ``sheet_name``, ``row``, ``col`` (both 1-based, as in
    Excel), ``value_type`` (number, text, error, bool or date), ``number`` and ``text``.
    """
    frames = []
    for p in sorted(raw_root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in SPREADSHEET_EXT or p.name.startswith("~$"):
            continue
        rp = relpath(p, raw_root)
        for si, sname, cells in read_cells(p):
            if cells.empty:
                continue
            frames.append(cells.assign(file=rp, sheet_index=si, sheet_name=str(sname)))
    out = pd.concat(frames, ignore_index=True)
    out = out[["file", "sheet_index", "sheet_name", "row", "col", "value_type", "number", "text"]]
    out["row"] = out["row"].astype("int32")
    out["col"] = out["col"].astype("int32")
    return out


def merged_ranges(raw_root: Path) -> pd.DataFrame:
    """Merged-cell ranges of every sheet (1-based, inclusive bounds).

    ``.xlsx`` ranges come from openpyxl; ``.xls`` ranges from xlrd. A file whose ranges cannot
    be read is skipped with a note rather than stopping the build.
    """
    rows = []
    for p in sorted(raw_root.rglob("*")):
        if not p.is_file() or p.name.startswith("~$"):
            continue
        rp = relpath(p, raw_root)
        try:
            if p.suffix.lower() == ".xlsx":
                import openpyxl
                wb = openpyxl.load_workbook(p, read_only=False)
                for ws in wb.worksheets:
                    for m in ws.merged_cells.ranges:
                        rows.append({"file": rp, "sheet_name": ws.title, "first_row": m.min_row,
                                     "first_col": m.min_col, "last_row": m.max_row, "last_col": m.max_col})
            elif p.suffix.lower() == ".xls":
                import xlrd
                wb = xlrd.open_workbook(p, formatting_info=True)
                for sh in wb.sheets():
                    for rlo, rhi, clo, chi in sh.merged_cells:
                        rows.append({"file": rp, "sheet_name": sh.name, "first_row": rlo + 1,
                                     "first_col": clo + 1, "last_row": rhi, "last_col": chi})
        except Exception as exc:  # pragma: no cover - depends on the reader libraries
            rows.append({"file": rp, "sheet_name": f"(not read: {type(exc).__name__})", "first_row": 0,
                         "first_col": 0, "last_row": 0, "last_col": 0})
    return pd.DataFrame(rows, columns=["file", "sheet_name", "first_row", "first_col", "last_row", "last_col"])
