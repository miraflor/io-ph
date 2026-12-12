"""Registers: descriptive tables about the published tables, their items and their sectors.

* table register   one row per published table (year, level, kind, unit, what the file says);
* item register    one row per row item and column item of every table, with its standard
                   concept from the vocabulary;
* sector register  one row per sector of every published sector list (year, level), with
                   names from the best available source, the 2018 activity names, the 1977
                   PSIC codes of 1994, and the parent codes of the published within-year
                   classifications (2000: 240 -> 60 -> 11; 2018: 240 -> 80 -> 16).

Why within-year parents matter: they let a user collapse a year to its own coarser published
level and check the result against the published coarser table (see ``checks.py``).

The classification files are read with the same reader as the raw layer
(``raw.read_sheet_grid``), so their codes keep the form in which they are stored (the
1994 code "001" stays "001"). Codes are compared by their integer value (``_num``), so the
form does not change which parent or name a sector gets.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from .parse import Parsed, text_of
from .raw import read_sheet_grid
from .specs import KINDS, TableSpec


# ---------------------------------------------------------------------------
# Table register
# ---------------------------------------------------------------------------
def table_register(parsed: dict[str, Parsed]) -> pd.DataFrame:
    """One row per published table, with layout counts and what the file states."""
    rows = []
    for tid, p in parsed.items():
        s: TableSpec = p.spec
        rows.append({
            "table_id": tid, "year": s.year, "level": s.level, "kind": s.kind,
            "kind_description": KINDS[s.kind], "file": s.path, "sheet": str(s.sheet),
            "row_axis": s.row_axis, "col_axis": s.col_axis,
            "n_row_items": len(p.rows), "n_col_items": len(p.cols),
            "n_sector_rows": s.n_sector_rows, "n_sector_cols": s.n_sector_cols,
            "n_values": int(p.values.value.notna().sum()),
            "n_text_values": int(p.values.value_text.notna().sum()),
            "n_residue_cells": int((p.cell_roles.role == "residue").sum()),
            "unit": s.unit, "to_million": s.to_million, "flows": s.flows,
            "stated_basis": s.stated_basis, "stated_method": s.stated_method,
            "title": " / ".join(p.header_text), "notes": s.notes,
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Item register
# ---------------------------------------------------------------------------
def item_register(parsed: dict[str, Parsed]) -> pd.DataFrame:
    """Every row item and column item of every table (vocabulary columns are added later)."""
    frames = []
    for tid, p in parsed.items():
        r = p.rows.assign(table_id=tid, axis="row").rename(columns={"src_row": "src_index"})
        c = p.cols.assign(table_id=tid, axis="col").rename(columns={"src_col": "src_index"})
        frames += [r, c]
    out = pd.concat(frames, ignore_index=True)
    return out[["table_id", "axis", "position", "code", "label", "role", "src_index"]]


def attach_vocabulary(items: pd.DataFrame, tables: pd.DataFrame, vocab: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Add ``concept``, ``series_concept``, ``item_role`` and ``sign`` to non-sector items.

    Returns the enriched items and the list of native items that the vocabulary does not
    cover (so the build can report them instead of guessing silently).
    """
    it = items.merge(tables[["table_id", "year", "kind"]], on="table_id", how="left")
    key = ["year", "kind", "axis", "code", "label"]
    v = vocab[key + ["concept", "series_concept", "item_role", "sign"]].copy()
    v["code"] = v["code"].fillna("").astype(str)
    v["label"] = v["label"].fillna("").astype(str)
    it = it.merge(v, on=key, how="left", validate="many_to_one")
    sector = it.role == "sector"
    it.loc[sector, ["concept", "series_concept", "item_role"]] = ["sector", "sector", "sector"]
    it.loc[sector, "sign"] = 1
    missing = it[it.concept.isna()][key].drop_duplicates()
    it["concept"] = it["concept"].fillna("other")
    it["series_concept"] = it["series_concept"].fillna("")
    it["item_role"] = it["item_role"].fillna("other")
    it["sign"] = it["sign"].fillna(1).astype(int)
    return it.drop(columns=["year", "kind"]), missing


# ---------------------------------------------------------------------------
# Classification files
# ---------------------------------------------------------------------------
def read_tree(path: Path, first_row: int, levels: list[tuple[int, int, int]]) -> pd.DataFrame:
    """Read a published classification into one row per finest sector with its parents.

    ``levels`` lists ``(level_size, code_col, desc_col)`` from coarse to fine. The files
    print a parent code only on the first line of its block (merged cells), so the last
    seen parent is carried down until a new one appears.
    """
    df = read_sheet_grid(path, 0)
    cur = {lev: ("", "") for lev, _, _ in levels}
    out = []
    finest = levels[-1]
    for i in range(first_row, df.shape[0]):
        for lev, cc, dc in levels:
            code, desc = text_of(df.iat[i, cc]), text_of(df.iat[i, dc])
            if code:
                cur[lev] = (code, desc or cur[lev][1])
        if not re.fullmatch(r"\d{1,3}", text_of(df.iat[i, finest[1]])):
            continue
        rec = {}
        for lev, _, _ in levels:
            rec[f"code_{lev}"], rec[f"desc_{lev}"] = cur[lev]
        out.append(rec)
    return pd.DataFrame(out)


def _num(code: str):
    """Integer value of a numeric code, so that "024", "24" and "24.0" compare equal."""
    return int(code) if str(code).strip().isdigit() else code


def _names_1990(raw_root: Path) -> dict[int, str]:
    df = read_sheet_grid(raw_root / "1990/177-DESC.xls", 0)
    return {int(text_of(df.iat[i, 1])): text_of(df.iat[i, 3])
            for i in range(df.shape[0]) if re.fullmatch(r"\d{1,3}", text_of(df.iat[i, 1]))}


def _names_1994_59(raw_root: Path) -> dict[int, str]:
    df = read_sheet_grid(raw_root / "1994/59/59-DESC.xls", 0)
    return {int(text_of(df.iat[i, 0])): text_of(df.iat[i, 1])
            for i in range(df.shape[0]) if re.fullmatch(r"\d{1,3}", text_of(df.iat[i, 0]))}


def _psic_1994(raw_root: Path) -> dict[int, str]:
    """1977 PSIC codes of each 1994 commodity, as "code description" joined by "; "."""
    df = read_sheet_grid(raw_root / "1994/229/IO-PSIC.xls", 0)
    out, cur = {}, None
    for i in range(2, df.shape[0]):
        k = text_of(df.iat[i, 0])
        if re.fullmatch(r"\d{3}", k):
            cur = int(k); out[cur] = []
        if cur is not None and text_of(df.iat[i, 5]):
            out[cur].append(f"{text_of(df.iat[i, 5])} {text_of(df.iat[i, 6])}")
    return {k: "; ".join(v) for k, v in out.items()}


def sector_register(parsed: dict[str, Parsed], raw_root: Path) -> pd.DataFrame:
    """One row per sector of every published sector list.

    The sector list of a (year, level) is taken from the row items of its transactions table.
    """
    n90, n94, psic = _names_1990(raw_root), _names_1994_59(raw_root), _psic_1994(raw_root)
    t2000 = read_tree(raw_root / "2000/2000 IO Sector Classification Apr 26_0.xls", 4,
                      [(11, 0, 1), (60, 2, 3), (240, 4, 5)])
    t2018 = read_tree(raw_root / "2018/2018 Input-Output Industry Classification_0.xlsx", 10,
                      [(16, 0, 1), (80, 2, 3), (240, 4, 5)])
    rows = []
    for tid, p in parsed.items():
        s = p.spec
        if s.kind != "transactions":
            continue
        secr = p.rows[p.rows.role == "sector"]
        secc = p.cols[p.cols.role == "sector"]
        for (_, r), (_, c) in zip(secr.iterrows(), secc.iterrows()):
            name, src = r.label, "table"
            if s.year == 1990:
                name, src = n90.get(int(r.code), ""), "1990/177-DESC.xls"
            elif s.year == 1994 and s.level == 59 and not name:
                name, src = n94.get(int(r.code), ""), "1994/59/59-DESC.xls"
            rows.append({
                "year": s.year, "level": s.level, "position": int(r.position), "code": r.code,
                "name": name, "name_source": src,
                "activity_name": c.label if s.year == 2018 else "",
                "psic1977": psic.get(_num(r.code), "") if (s.year == 1994 and s.level == 229) else "",
            })
    sec = pd.DataFrame(rows)

    # Parent codes from the published within-year classifications. The coarser tables use
    # their own code formats, so parents are matched on the integer value of the code and
    # then written in the format of the coarser table.
    def code_lookup(year, level):
        d = sec[(sec.year == year) & (sec.level == level)]
        return {_num(c): c for c in d.code}

    for year, tree, levels in ((2000, t2000, (11, 60, 240)), (2018, t2018, (16, 80, 240))):
        fine = levels[-1]
        for coarse in levels[:-1]:
            look = code_lookup(year, coarse)
            m = {_num(a): look.get(_num(b), "") for a, b in zip(tree[f"code_{fine}"], tree[f"code_{coarse}"])}
            mask = (sec.year == year) & (sec.level == fine)
            sec.loc[mask, f"parent_{coarse}"] = sec.loc[mask, "code"].map(lambda c: m.get(_num(c), ""))
        # middle level -> top level
        mid, top = levels[1], levels[0]
        look = code_lookup(year, top)
        m = {_num(a): look.get(_num(b), "") for a, b in zip(tree[f"code_{mid}"], tree[f"code_{top}"])}
        mask = (sec.year == year) & (sec.level == mid)
        sec.loc[mask, f"parent_{top}"] = sec.loc[mask, "code"].map(lambda c: m.get(_num(c), ""))
    for col in ("parent_11", "parent_60", "parent_16", "parent_80"):
        if col not in sec:
            sec[col] = ""
    sec[["parent_11", "parent_60", "parent_16", "parent_80"]] = sec[["parent_11", "parent_60", "parent_16", "parent_80"]].fillna("")
    return sec, t2000, t2018
