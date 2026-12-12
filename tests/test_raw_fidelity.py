"""Independent check of the raw cell layer: read every source spreadsheet a second time and
compare every non-empty cell with ``raw_cells.parquet``.

The question
------------
The build reads ``.xlsx`` files with openpyxl and ``.xls`` files with xlrd
(``src/io_ph/build/raw.py``). Does the raw layer hold exactly the cells of the files: the same
coordinates, the same stored type (number, text, error value) and the same value?

Why a second reader
-------------------
A test that read the files with the same libraries as the build would repeat their mistakes.
An earlier version of the build read the files through ``pandas.read_excel``, and its own
checks, also built on pandas, could not see that pandas had converted 1,175 text codes such
as "001" to numbers and had dropped 10 cells that hold Excel error values. So this test uses
readers that share no code with the build:

* ``.xlsx`` files are read from their XML with the Python standard library (``zipfile`` and
  ``xml.etree``). The type of each cell comes from the file itself: a shared or inline string
  is text, ``t="e"`` is an error value, ``t="b"`` a boolean, no type a number.
* ``.xls`` files are read with python-calamine, a separate implementation of the format.

Where it works and where it does not
------------------------------------
It works for every cell whose value both readers can see. It cannot check error values in
``.xls`` files, because python-calamine reports an error cell as empty. The test fails
if a legacy error is present in the raw layer; the current ``.xls`` files contain none. A
number shown with a date format is a number in the XML reader and a date in the raw layer;
it is accepted when the raw layer keeps the same serial number. A date that both readers
report as a date is compared as a moment in time, not as text, because the readers write
dates differently ("2000-01-01 00:00:00" or "2000-01-01T00:00:00"). The current files
contain no dates.
"""
from __future__ import annotations

import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from io_ph import config

KEY = ["file", "sheet_index", "row", "col"]
_REF = re.compile(r"([A-Z]+)(\d+)$")


# ---------------------------------------------------------------------------
# Reader 1: .xlsx from its XML (standard library only)
# ---------------------------------------------------------------------------
def _local(tag: str) -> str:
    """Tag or attribute name without its XML namespace."""
    return tag.rsplit("}", 1)[-1]


def _col_number(letters: str) -> int:
    """Excel column letters to a 1-based number: A -> 1, Z -> 26, AA -> 27."""
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n


def _string_item(node) -> str:
    """Text of a shared-string item or an inline string: plain text or rich-text runs.

    Phonetic hints (``rPh``) are not part of the text and are skipped.
    """
    parts = []
    for child in node:
        tag = _local(child.tag)
        if tag == "t":
            parts.append(child.text or "")
        elif tag == "r":
            parts.extend(g.text or "" for g in child if _local(g.tag) == "t")
    return "".join(parts)


def _xlsx_sheet_cells(xml: bytes, shared: list[str]) -> list[tuple]:
    """Non-empty cells of one worksheet part as (row, col, kind, number, text)."""
    root = ET.fromstring(xml)
    sheet_data = next(el for el in root if _local(el.tag) == "sheetData")
    out, row_no = [], 0
    for row in sheet_data:
        row_no = int(row.get("r", row_no + 1))
        col_no = 0
        for c in row:
            if _local(c.tag) != "c":
                continue
            ref = c.get("r")
            if ref:
                m = _REF.match(ref)
                col_no, r = _col_number(m.group(1)), int(m.group(2))
            else:  # a writer may omit the reference; cells then follow each other
                col_no, r = col_no + 1, row_no
            kind = c.get("t", "n")
            v = inline = None
            for g in c:
                tag = _local(g.tag)
                if tag == "v":
                    v = g.text
                elif tag == "is":
                    inline = _string_item(g)
            if kind == "inlineStr":
                if inline:
                    out.append((r, col_no, "text", np.nan, inline))
            elif v is None:
                continue  # a cell with formatting only
            elif kind == "s":
                if shared[int(v)] != "":
                    out.append((r, col_no, "text", np.nan, shared[int(v)]))
            elif kind == "str":  # text result of a formula
                out.append((r, col_no, "text", np.nan, v))
            elif kind == "e":
                out.append((r, col_no, "error", np.nan, v))
            elif kind == "b":
                out.append((r, col_no, "bool", float(v != "0"), str(v != "0")))
            elif kind == "d":  # a date written as ISO text
                out.append((r, col_no, "date", np.nan, v))
            else:
                out.append((r, col_no, "number", float(v), None))
    return out


def xlsx_cells(path: Path) -> list[tuple[int, str, list[tuple]]]:
    """Every worksheet of an .xlsx file, in workbook order, as (sheet_index, name, cells)."""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            shared = [_string_item(si) for si in ET.fromstring(z.read("xl/sharedStrings.xml"))
                      if _local(si.tag) == "si"]
        # Worksheets only (chart sheets hold no cells), in the order the workbook lists them.
        target = {}
        for rel in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")):
            if rel.get("Type", "").endswith("/worksheet"):
                t = rel.get("Target")
                target[rel.get("Id")] = t.lstrip("/") if t.startswith("/") else posixpath.normpath("xl/" + t)
        sheets = []
        for el in ET.fromstring(z.read("xl/workbook.xml")).iter():
            if _local(el.tag) == "sheet":
                rid = next(v for k, v in el.attrib.items() if _local(k) == "id")
                if rid in target:
                    sheets.append((el.get("name"), target[rid]))
        return [(i, name, _xlsx_sheet_cells(z.read(part), shared)) for i, (name, part) in enumerate(sheets)]


# ---------------------------------------------------------------------------
# Reader 2: .xls with python-calamine
# ---------------------------------------------------------------------------
def xls_cells(path: Path) -> list[tuple[int, str, list[tuple]]]:
    """Every sheet of an .xls file as (sheet_index, name, cells), read with python-calamine."""
    from python_calamine import CalamineWorkbook

    wb = CalamineWorkbook.from_path(str(path))
    out = []
    for i, name in enumerate(wb.sheet_names):
        cells = []
        rows = wb.get_sheet_by_index(i).to_python(skip_empty_area=False)  # row 0 is row 1 of the sheet
        for r, row in enumerate(rows, start=1):
            for c, v in enumerate(row, start=1):
                if v is None or (isinstance(v, str) and v == ""):
                    continue  # empty, or an error value (python-calamine reports both as "")
                if isinstance(v, bool):
                    cells.append((r, c, "bool", float(v), str(v)))
                elif isinstance(v, (int, float)):
                    cells.append((r, c, "number", float(v), None))
                elif isinstance(v, str):
                    cells.append((r, c, "text", np.nan, v))
                else:  # date, time or duration
                    cells.append((r, c, "date", np.nan, v.isoformat() if hasattr(v, "isoformat") else str(v)))
        out.append((i, name, cells))
    return out


def independent_cells(raw_root: Path) -> pd.DataFrame:
    """Every non-empty cell of every spreadsheet, read with the two readers above."""
    frames = []
    for p in sorted(raw_root.rglob("*")):
        ext = p.suffix.lower()
        if not p.is_file() or ext not in (".xls", ".xlsx") or p.name.startswith("~$"):
            continue
        rel = p.relative_to(raw_root).as_posix()
        for si, name, cells in (xlsx_cells(p) if ext == ".xlsx" else xls_cells(p)):
            if cells:
                df = pd.DataFrame(cells, columns=["row", "col", "kind", "number", "text"])
                frames.append(df.assign(file=rel, sheet_index=si, sheet_name=name))
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def compared(db):
    """Independent cells and stored raw cells, merged on file, sheet, row and column."""
    stored = db.raw_cells()[KEY + ["sheet_name", "value_type", "number", "text"]].copy()
    stored["row"] = stored["row"].astype(int)
    stored["col"] = stored["col"].astype(int)
    ind = independent_cells(config.raw_dir())
    return ind.merge(stored, on=KEY, how="outer", indicator=True, suffixes=("_ind", "_raw"),
                     validate="one_to_one")


def same_moment(a: pd.Series, b: pd.Series) -> pd.Series:
    """True where two date texts name the same moment, whatever format each reader wrote.

    "2000-01-01 00:00:00", "2000-01-01T00:00:00" and "2000-01-01" are the same moment. Text
    that is not a date never matches, so such a cell fails the test.
    """
    ta = pd.to_datetime(a, errors="coerce", format="mixed", utc=True)
    tb = pd.to_datetime(b, errors="coerce", format="mixed", utc=True)
    return ta.notna() & tb.notna() & (ta == tb)


def _examples(df: pd.DataFrame, n: int = 10) -> str:
    cols = [c for c in KEY + ["kind", "number_ind", "text_ind", "value_type", "number_raw", "text_raw"] if c in df]
    return df[cols].head(n).to_string(index=False)


def test_every_cell_of_the_files_is_in_the_raw_layer(compared):
    missing = compared[compared._merge == "left_only"]
    assert missing.empty, f"{len(missing)} cells of the files are missing from the raw layer:\n{_examples(missing)}"


def test_the_raw_layer_holds_no_cell_that_the_files_lack(compared):
    extra = compared[compared._merge == "right_only"]
    # Calamine cannot independently verify legacy error cells. Fail closed rather than
    # granting a blanket exception: the current archived XLS files contain none.
    assert extra.empty, f"{len(extra)} raw cells are not in the files:\n{_examples(extra)}"


def test_every_cell_keeps_its_stored_type_and_value(compared):
    both = compared[compared._merge == "both"]
    kind, vtype = both["kind"], both["value_type"]
    same_number = both["number_ind"] == both["number_raw"]
    same_text = both["text_ind"] == both["text_raw"]
    is_date = kind.eq("date") & vtype.eq("date")
    same_date = pd.Series(False, index=both.index)
    same_date[is_date] = same_moment(both.loc[is_date, "text_ind"], both.loc[is_date, "text_raw"])
    ok = (
        (kind.eq("number") & vtype.eq("number") & same_number)
        | (kind.eq("number") & vtype.eq("date") & same_number)  # a date keeps its serial number
        | (kind.eq("text") & vtype.eq("text") & same_text)
        | (kind.eq("error") & vtype.eq("error") & same_text)
        | (kind.eq("bool") & vtype.eq("bool") & same_number)
        | (is_date & same_date)
    ) & (both["sheet_name_ind"] == both["sheet_name_raw"])
    bad = both[~ok]
    assert bad.empty, f"{len(bad)} raw cells differ from the files in type or value:\n{_examples(bad)}"


@pytest.mark.parametrize("file,sheet,row,col,value_type,text", [
    # Text codes that pandas used to turn into numbers.
    ("2000/240-Sector Transaction Table , 2000.xlsx", "Transaction table", 4, 3, "text", "001"),
    ("2018/2018 Supply and Use Tables.xlsx", "240_Supply", 11, 4, "text", "001"),
    ("1994/59/59-DESC.xls", "A", 1, 1, "text", "001"),
    # Excel error values that pandas used to drop.
    ("2000/240-Sector Transaction Table , 2000.xlsx", "Transaction table", 252, 213, "error", "#REF!"),
    ("2018/240-Industry Technical Coefficient Matrix, 2018.xlsx", "240 TC", 252, 212, "error", "#VALUE!"),
])
def test_cells_that_pandas_used_to_change(db, file, sheet, row, col, value_type, text):
    rc = db.raw_cells(file=file, sheet=sheet)
    cell = rc[(rc.row == row) & (rc.col == col)]
    assert len(cell) == 1
    assert cell.value_type.iloc[0] == value_type
    assert cell.text.iloc[0] == text
    assert pd.isna(cell.number.iloc[0])


def test_row_and_column_codes_agree_in_symmetric_tables(db):
    """Codes are read as printed, so a table with the same axis on both sides lists the same
    sector codes on both sides (the 2000 column codes used to read 1, 2, 3 and the row codes
    001, 002, 003)."""
    items = db._load("items")
    for t in db.tables[db.tables.row_axis == db.tables.col_axis].itertuples():
        it = items[(items.table_id == t.table_id) & (items.role == "sector")]
        rows = it[it.axis == "row"].sort_values("position").code.tolist()
        cols = it[it.axis == "col"].sort_values("position").code.tolist()
        if len(rows) == len(cols):
            assert rows == cols, t.table_id

def test_legacy_error_cells_require_independent_reader_support(db):
    # Calamine conflates legacy XLS errors with empty cells. Do not claim coverage of
    # such cells if future inputs contain them; the current corpus contains none.
    raw = db.raw_cells()
    assert not (raw.file.str.lower().str.endswith(".xls") & raw.value_type.eq("error")).any()


def test_dates_are_compared_as_moments():
    a = pd.Series(["2000-01-01 00:00:00", "2000-01-01", "2000-01-02", "not a date"])
    b = pd.Series(["2000-01-01T00:00:00", "2000-01-01T00:00:00", "2000-01-01T00:00:00", "not a date"])
    assert same_moment(a, b).tolist() == [True, True, False, False]
