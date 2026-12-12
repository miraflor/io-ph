"""Interpret one published table: find its row items, column items and values.

The question this module answers
--------------------------------
Given a sheet and its layout specification (``specs.py``), which cells are the codes and
names of the rows, which are the codes and names of the columns, and which are the numbers
at their intersections?

The output is deliberately plain:

* ``rows`` / ``cols``  one record per row item / column item, numbered by position (1, 2, ...)
  in the order printed. ``role`` is ``sector`` for the first ``n_sector_rows`` items and
  ``other`` for the rest (totals, final demand, primary inputs, indicators).
* ``values``           one record per non-empty cell at a (row item, column item) crossing. A
  number goes to ``value``; text in a number position goes to ``value_text``, including a
  single dash ("-") printed where a number would be, so that nothing is silently turned into
  zero. A line of separator characters (several dashes, equal signs or bars) is not a value.
* ``cell_roles``       one record per non-empty cell of the sheet, saying how it was used:
  ``value``, ``row_item``, ``col_item``, ``title`` (above the header), ``corner`` (header
  labels at the top left), ``separator`` (lines of dashes or equal signs from the Lotus
  files) or ``residue`` (anything outside the table, such as macro notes or check columns).

A cell is never dropped: if it is not a value or a label it becomes ``residue``, and the
residue is visible in the store and in the issue register.

Where the cells come from
-------------------------
The sheet is read as a grid of the cells of the raw layer (``raw.sheet_grid``): numbers as
floats, everything else as its stored text, empty cells as ``None``. The grid has no column
types, so a code printed as the text "001" is read as "001", and the text "NA" is read as
"NA" rather than as a missing value. During the build the grid is made from the raw layer
itself, so a value can only be a cell that the raw layer holds.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .raw import read_sheet_grid
from .specs import TableSpec

#: Cells made only of separator characters (=, -, |, spaces): drawing lines of old sheets.
#: A single dash at an item crossing is the exception: it is a printed marker in a number
#: position, so ``parse_table`` keeps it as a text value.
SEP = re.compile(r"^[=\-|\s]*$")


def text_of(v) -> str:
    """Text of a cell for use as a code or a name.

    Whole numbers lose their ``.0`` (so the 1990 code ``1.0`` becomes ``"1"``), line breaks
    become spaces, and surrounding spaces are removed. Codes stored as text (``"001"``) keep
    their leading zeros.
    """
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).replace("\n", " ").strip()


def is_number(v) -> bool:
    """True for real numbers (booleans excluded, NaN excluded)."""
    return isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool) and not (
        isinstance(v, float) and np.isnan(v))


@dataclass
class Parsed:
    """Result of interpreting one table."""

    spec: TableSpec
    rows: pd.DataFrame
    cols: pd.DataFrame
    values: pd.DataFrame
    cell_roles: pd.DataFrame
    header_text: list[str]


def parse_table(spec: TableSpec, raw_root: Path, sheet_cache: dict | None = None) -> Parsed:
    """Interpret one table according to its specification.

    ``sheet_cache`` maps ``(path, sheet)`` to a grid made by ``raw.sheet_grid``. The build
    fills it from the raw layer, so the table is interpreted from exactly the stored cells
    (and the 2018 supply and use tables, which share one workbook, are read once). Without a
    cached grid, the sheet is read from the file with the same reader as the raw layer.
    """
    key = (spec.path, spec.sheet)
    if sheet_cache is not None and key in sheet_cache:
        df = sheet_cache[key]
    else:
        df = read_sheet_grid(raw_root / spec.path, spec.sheet)
        if sheet_cache is not None:
            sheet_cache[key] = df
    nr, nc = df.shape
    cell = df.iat  # fast scalar access

    # ---- Title text: everything above the code row (titles, units, notes).
    header_text = []
    for i in range(spec.code_row):
        for j in range(nc):
            t = text_of(cell[i, j])
            if t and not SEP.match(t):
                header_text.append(t)

    # ---- Column items: one per column from first_col on that has a code or a name.
    cols = []
    for j in range(spec.first_col, nc):
        code = text_of(cell[spec.code_row, j])
        name = text_of(cell[spec.name_row, j]) if spec.name_row is not None else ""
        if spec.name_row is None and spec.code_row + 1 < nr:
            # The Lotus files have no name row, but sometimes a second header line
            # (for example "Linkages" under "Forward"); use it as the name.
            extra = text_of(cell[spec.code_row + 1, j])
            if extra and not SEP.match(extra):
                name = extra
        if SEP.match(code):
            code = ""
        if not code and not name:
            continue
        cols.append({"src_col": j + 1, "code": code, "label": name})
    for k, c in enumerate(cols):
        c["position"] = k + 1
        c["role"] = "sector" if k < spec.n_sector_cols else "other"

    # ---- Row items: one per row from first_row on that has a code or a label.
    rows = []
    for i in range(spec.first_row, nr):
        code = text_of(cell[i, spec.row_code_col])
        label = text_of(cell[i, spec.row_label_col]) if spec.row_label_col is not None else ""
        code = "" if SEP.match(code) else code
        label = "" if SEP.match(label) else label
        if not code and not label:
            continue
        rows.append({"src_row": i + 1, "code": code, "label": label})
    for k, r in enumerate(rows):
        r["position"] = k + 1
        r["role"] = "sector" if k < spec.n_sector_rows else "other"

    # ---- Values: every non-empty cell at a (row item, column item) crossing.
    vals = []
    col_src = [(c["src_col"] - 1, c["position"]) for c in cols]
    for r in rows:
        i = r["src_row"] - 1
        for j, cpos in col_src:
            v = cell[i, j]
            t = text_of(v)
            if t == "":
                continue
            if is_number(v):
                vals.append((r["position"], cpos, float(v), None, i + 1, j + 1))
            elif t == "-" or not SEP.match(t):
                # Text in a number position, kept as text: a single dash ("-"), an Excel error
                # value ("#VALUE!") or a word. What a dash means is left to the reader of the
                # table (see the missing-value policy in matrices.py); it is never stored as 0.
                vals.append((r["position"], cpos, np.nan, t, i + 1, j + 1))
    values = pd.DataFrame(vals, columns=["row_pos", "col_pos", "value", "value_text", "src_row", "src_col"])

    # ---- Role of every non-empty cell of the sheet (proof that nothing was dropped).
    value_cells = set(zip(values.src_row, values.src_col))
    row_item_rows = {r["src_row"] for r in rows}
    col_item_cols = {c["src_col"] for c in cols}
    label_cols = {spec.row_code_col + 1} | ({spec.row_label_col + 1} if spec.row_label_col is not None else set())
    header_rows = {spec.code_row + 1} | ({spec.name_row + 1} if spec.name_row is not None else set())
    if spec.name_row is None:
        header_rows.add(spec.code_row + 2)  # the optional second header line
    roles = []
    arr = df.to_numpy(dtype=object)
    for i, j in zip(*np.nonzero(pd.notna(df).to_numpy())):
        t = text_of(arr[i, j])
        if t == "" and not (isinstance(arr[i, j], str) and arr[i, j] != ""):
            continue
        R, C = i + 1, j + 1
        if (R, C) in value_cells:
            role = "value"
        elif t == "" or SEP.match(t):
            role = "separator"
        elif R in row_item_rows and C in label_cols:
            role = "row_item"
        elif R in header_rows and C in col_item_cols:
            role = "col_item"
        elif i < spec.code_row:
            role = "title"
        elif i < spec.first_row and j < spec.first_col:
            role = "corner"
        else:
            role = "residue"
        roles.append((R, C, role))
    cell_roles = pd.DataFrame(roles, columns=["row", "col", "role"])

    return Parsed(spec=spec, rows=pd.DataFrame(rows), cols=pd.DataFrame(cols), values=values,
                  cell_roles=cell_roles, header_text=header_text)
