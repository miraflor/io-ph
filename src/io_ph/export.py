"""Write tables and data frames to CSV, JSON, Parquet or Excel.

Formats and layouts
-------------------
A :class:`~io_ph.matrices.Table` can be written in two layouts:

* ``wide``  as printed: one row per row item, one column per column item. CSV files get a
            two-line header ``(key, label)`` and two index columns ``(key, label)``; read
            them back with ``pd.read_csv(path, header=[0, 1], index_col=[0, 1])``.
* ``long``  one record per non-blank cell, with full descriptions of its row and column
            (best for databases and for stacking several years).

JSON always contains ``meta``, ``rows``, ``cols`` and ``data`` (a list of rows, with
``null`` for blank cells), so a program can rebuild the table without guessing.
Parquet always uses the long layout. Excel gets the wide table plus sheets for the row and
column dictionaries and the metadata.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from .matrices import Table

FORMATS = ("csv", "json", "parquet", "xlsx")


def _clean(v):
    """Make a value JSON-safe (NaN -> None, numpy numbers -> Python numbers)."""
    if v is pd.NA or v is pd.NaT:
        return None
    if isinstance(v, (np.floating, float)):
        return float(v) if math.isfinite(v) else None
    if isinstance(v, np.bool_):
        return bool(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    return v


def table_to_dict(t: Table) -> dict:
    """A JSON-ready description of a table: meta, rows, cols and the data grid."""
    cols_keep = ["key", "position", "code", "label", "role", "concept", "series_concept", "item_role", "sign"]
    return {
        "meta": _clean({k: v for k, v in t.meta.items()}),
        "rows": [_clean(r) for r in t.rows[[c for c in cols_keep if c in t.rows]].to_dict("records")],
        "cols": [_clean(r) for r in t.cols[[c for c in cols_keep if c in t.cols]].to_dict("records")],
        "data": _clean(t.data.to_numpy().tolist()),
        "text": [] if t.text is None else _clean(t.text.to_dict("records")),
    }


def table_to_csv_text(t: Table, layout: str = "wide") -> str:
    """CSV text of a table (used by the API and the MCP server)."""
    if layout == "long":
        return t.long().to_csv(index=False)
    return t.to_wide().to_csv()


def write_table(t: Table, path: str | Path, fmt: str | None = None, layout: str = "wide") -> Path:
    """Write a table to ``path`` in ``fmt`` (guessed from the file extension when omitted)."""
    path = Path(path)
    fmt = (fmt or path.suffix.lstrip(".")).lower()
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "csv":
        (t.long().to_csv(path, index=False) if layout == "long" else t.to_wide().to_csv(path))
    elif fmt == "json":
        path.write_text(json.dumps(table_to_dict(t), allow_nan=False), encoding="utf-8")
    elif fmt == "parquet":
        lg = t.long()
        for c in lg.columns:  # parquet needs one type per column
            if lg[c].dtype == object:
                lg[c] = lg[c].astype("string")
        lg.to_parquet(path, index=False)
    elif fmt == "xlsx":
        with pd.ExcelWriter(path, engine="openpyxl") as xw:
            t.to_wide().to_excel(xw, sheet_name="table")
            t.rows.to_excel(xw, sheet_name="rows", index=False)
            t.cols.to_excel(xw, sheet_name="cols", index=False)
            if t.text is not None and not t.text.empty:
                t.text.to_excel(xw, sheet_name="text", index=False)
            pd.DataFrame([{"field": k, "value": json.dumps(_clean(v)) if isinstance(v, (list, dict)) else v}
                          for k, v in t.meta.items()]).to_excel(xw, sheet_name="meta", index=False)
    else:
        raise ValueError(f"unknown format '{fmt}'; use one of {FORMATS}")
    return path


def write_frame(df: pd.DataFrame, path: str | Path, fmt: str | None = None) -> Path:
    """Write any data frame (registers, groups, panels) in the chosen format."""
    path = Path(path)
    fmt = (fmt or path.suffix.lstrip(".")).lower()
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "csv":
        df.to_csv(path, index=False)
    elif fmt == "json":
        path.write_text(json.dumps([_clean(r) for r in df.to_dict("records")], allow_nan=False), encoding="utf-8")
    elif fmt == "parquet":
        d = df.copy()
        for c in d.columns:
            if d[c].dtype == object:
                d[c] = d[c].astype(str)
        d.to_parquet(path, index=False)
    elif fmt == "xlsx":
        df.to_excel(path, index=False, engine="openpyxl")
    else:
        raise ValueError(f"unknown format '{fmt}'; use one of {FORMATS}")
    return path
