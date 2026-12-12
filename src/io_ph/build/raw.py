"""The raw cell layer: every non-empty cell of every sheet of every source spreadsheet.

Why this layer exists
---------------------
Interpreting a spreadsheet means deciding which cells are codes, which are names and which
are numbers. Those decisions can be wrong, and some cells fit no category at all (a Lotus
macro note in the 1990 import file, a check column in the 2018 supply sheet). If the store
kept only the interpreted values, such cells would be lost without anyone noticing.

So the first thing the build does is copy every non-empty cell, exactly as stored, into one
long table. Any sheet can be rebuilt from it, which makes the store lossless by construction.
The interpretation (``parse.py``) then points back to these cells, and every raw cell of an
interpreted sheet receives a ``role`` that says how it was used.

What "exactly as stored" means here
-----------------------------------
* Numbers are kept as 64-bit floats (``number``), which is how Excel stores them.
* Text is kept as written, including leading and trailing spaces (``text``).
* The source files contain no formulas, comments or hidden rows (checked when the store was
  first built), so the stored values are the full content. Merged-cell ranges are kept in a
  separate table because they carry meaning in the 2018 classification file.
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


def read_workbook(path: Path) -> dict[str, pd.DataFrame]:
    """All sheets of a workbook as data frames without headers (row 0 is the first row)."""
    return pd.read_excel(path, sheet_name=None, header=None, engine="calamine")


def _classify(values: np.ndarray) -> tuple[list[str], np.ndarray, list]:
    """Split raw Python values into (type, number, text) columns."""
    types, numbers, texts = [], np.full(len(values), np.nan), []
    for i, v in enumerate(values):
        if isinstance(v, bool):
            types.append("bool"); numbers[i] = float(v); texts.append(str(v))
        elif isinstance(v, (int, float, np.integer, np.floating)):
            types.append("number"); numbers[i] = float(v); texts.append(None)
        elif hasattr(v, "isoformat"):
            types.append("date"); texts.append(v.isoformat())
        else:
            types.append("text"); texts.append(str(v))
    return types, numbers, texts


def raw_cells(raw_root: Path) -> pd.DataFrame:
    """Every non-empty cell of every sheet of every spreadsheet under ``raw_root``.

    Columns: ``file``, ``sheet_index``, ``sheet_name``, ``row``, ``col`` (both 1-based, as in
    Excel), ``value_type`` (number, text, bool or date), ``number`` and ``text``.
    """
    frames = []
    for p in sorted(raw_root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in SPREADSHEET_EXT or p.name.startswith("~$"):
            continue
        rp = relpath(p, raw_root)
        for si, (sname, df) in enumerate(read_workbook(p).items()):
            arr = df.to_numpy(dtype=object)
            mask = pd.notna(df).to_numpy()
            # An empty string is not content; a string of spaces is kept (it was typed).
            if mask.any():
                empt = np.vectorize(lambda v: isinstance(v, str) and v == "")(arr)
                mask &= ~empt
            r, c = np.nonzero(mask)
            if len(r) == 0:
                continue
            types, numbers, texts = _classify(arr[r, c])
            frames.append(pd.DataFrame({
                "file": rp, "sheet_index": si, "sheet_name": str(sname),
                "row": r + 1, "col": c + 1,
                "value_type": types, "number": numbers, "text": texts,
            }))
    out = pd.concat(frames, ignore_index=True)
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
