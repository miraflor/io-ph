"""Checks run at the end of the build, using the finished store through the public API.

Each check answers a yes-or-no question about the data or about io-ph itself, and records
the number that decided it. Running the checks through :class:`~io_ph.store.Database`
(instead of on the parsed sheets) means they also test the query layer users will use.

Questions asked
---------------
* Does total input equal total output in every transaction table?          (identity)
* Do coefficients computed here equal the published ones?                  (published vs computed)
* Does the inverse computed here equal the published one?                  (published vs computed)
* Does model D applied to the 2018 supply and use tables give PSA's 2018 table?
* Does model B applied to the 1994 make and use matrices give PSA's 1994 59-sector table?
* Do the published coarser tables equal the finest table summed with the published
  classification? (2000: 240 -> 60 and 240 -> 11; 2018: 240 -> 80 and 240 -> 16)
* Does 1994 total use equal domestic use plus imports?
* Was every non-empty cell of every interpreted sheet given a role?        (losslessness)
* Is the concordance complete?
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _rel(a: np.ndarray, b: np.ndarray) -> float:
    """Largest absolute difference divided by the largest absolute value of the reference."""
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        return float("inf")
    return float(np.max(np.abs(a - b)) / max(np.max(np.abs(b)), 1e-300))


def _absolute(a: np.ndarray, b: np.ndarray) -> float:
    """Never let a missing coefficient disappear from a numerical check."""
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        return float("inf")
    return float(np.max(np.abs(a - b)))


def value_mismatches(values: pd.DataFrame, raw: pd.DataFrame) -> int:
    """Compare actual values and source coordinates, not just the number of cells."""
    key = ["table_id", "src_row", "src_col"]
    rc = raw.loc[raw.role == "value", ["table_id", "row", "col", "number", "text", "value_type"]].rename(
        columns={"row": "src_row", "col": "src_col"})
    if values.duplicated(key).any() or rc.duplicated(key).any():
        raise ValueError("Duplicate interpreted source-cell coordinates")
    m = values.merge(rc, on=key, how="outer", indicator=True, validate="one_to_one")
    num = m.value_type.eq("number")
    # Numeric cells must match exactly. The interpretation strips whitespace and normalizes
    # line breaks in text values, while the original spelling stays in the raw layer.
    numbers_equal = m.value.eq(m.number) & m.value_text.isna()
    normalized = m.text.fillna("").astype(str).str.replace("\n", " ", regex=False).str.strip()
    texts_equal = m.value.isna() & m.value_text.fillna("").eq(normalized)
    same = m._merge.eq("both") & ((num & numbers_equal) | (~num & texts_equal))
    return int((~same).sum())


def run_checks(db) -> pd.DataFrame:
    """Run every check and return one row per check."""
    out = []

    # A check that fails because of a documented data problem names the issue that explains
    # it, so "failed" never hides an unexplained problem.
    EXPLAINED = {"identity:1990_177_transactions": "1990-empty-columns",
                 "model_B:1994": "1994-transformation",
                 "aggregation:2000:240->60": "2000-60-conflict"}

    def rec(check_id, description, subject, value, threshold, note=""):
        passed = bool(value <= threshold)
        out.append({"check_id": check_id, "description": description, "subject": subject,
                    "value": float(value), "threshold": float(threshold), "passed": passed,
                    "explained_by_issue": "" if passed else EXPLAINED.get(check_id, ""), "note": note})

    T = db.tables
    # ---- identities: total input = total output (sector level), relative difference
    for r in T[T.kind == "transactions"].itertuples():
        t = db.table(table_id=r.table_id)
        to, ti = t.col_by_concept("total_output"), t.row_by_concept("total_input")
        if to is None or ti is None or to.isna().all():
            rec(f"identity:{r.table_id}", "total input equals total output", r.table_id, np.inf, 1e-6,
                "total output column missing or empty")
            continue
        rec(f"identity:{r.table_id}", "total input equals total output", r.table_id,
            _rel(ti.values, to.values), 1e-6)

    # ---- published coefficients and inverses against computed ones
    for r in T[T.kind == "coefficients"].itertuples():
        if r.year == 1990:
            continue
        pub = db.coefficients(r.year, r.level, "published").Z.values
        comp = db.coefficients(r.year, r.level, "computed").Z.values
        rec(f"coefficients:{r.table_id}", "computed coefficients equal published coefficients",
            r.table_id, _absolute(pub, comp), 1e-4, "absolute difference; published values are rounded")
    for r in T[T.kind == "inverse"].itertuples():
        pub = db.inverse(r.year, r.level, "published").Z.values
        comp = db.inverse(r.year, r.level, "computed").Z.values
        rec(f"inverse:{r.table_id}", "computed inverse equals published inverse",
            r.table_id, _absolute(pub, comp), 1e-3, "absolute difference; published values are rounded")

    # ---- supply and use transformations
    s18 = db.sut(2018)
    d = s18.to_io("D")
    pub = db.transactions(2018, 240)
    rec("model_D:2018", "model D applied to the 2018 supply and use tables equals the 2018 transaction table",
        "2018_240_supply;2018_240_use;2018_240_transactions", _rel(d.Z.values, pub.Z.values), 1e-9)
    hh_col = pub.cols.loc[pub.cols.concept.eq("household_consumption"), "key"].iloc[0]
    hh = pub.numeric(pub.sector_rows["key"].values, [hh_col]).iloc[:, 0].values
    rec("model_D_final_demand:2018", "model D household consumption equals the published column",
        "2018_240_use;2018_240_transactions", _rel(d.data.iloc[:240]["household_consumption"].values, hh), 1e-6)
    s94 = db.sut(1994)
    b = s94.to_io("B")
    pub94 = db.transactions(1994, 59)
    rec("model_B:1994", "model B applied to the 1994 make and use matrices equals the 1994 59-sector table",
        "1994_59_make;1994_59_use_commodity_by_industry;1994_59_transactions", _rel(b.Z.values, pub94.Z.values), 1e-6,
        "relative difference; a failure means PSA used another transformation")

    # ---- within-year aggregation with the published classifications
    sec = db.sectors
    for year, fine, coarse in ((2000, 240, 60), (2000, 240, 11), (2018, 240, 80), (2018, 240, 16)):
        f = db.transactions(year, fine)
        c = db.transactions(year, coarse)
        s = sec[(sec.year == year) & (sec.level == fine)].sort_values("position")
        parents = list(s[f"parent_{coarse}"])
        ccodes = list(c.sector_rows["code"])
        S = np.zeros((len(ccodes), len(parents)))
        for j, p in enumerate(parents):
            S[ccodes.index(p), j] = 1.0
        agg = S @ f.Z.values @ S.T
        rec(f"aggregation:{year}:{fine}->{coarse}", f"{year} {fine}-sector table summed with the published classification equals the {coarse}-sector table",
            f"{year}_{fine}_transactions;{year}_{coarse}_transactions", _rel(agg, c.Z.values), 1e-6)

    # ---- 1994: total = domestic + imports
    for lev in (229, 59, 11):
        tot = db.transactions(1994, lev, "total").Z.values
        dom = db.transactions(1994, lev, "domestic").Z.values
        imp = db.transactions(1994, lev, "imports").Z.values
        rec(f"domestic_plus_imports:1994:{lev}", "total flows equal domestic flows plus imports", f"1994_{lev}_transactions",
            _rel(dom + imp, tot), 1e-9)

    # ---- losslessness: every cell of an interpreted sheet has a role
    rc = db._load("raw_cells")
    interp = rc[rc.table_id.astype(str) != ""]
    rec("lossless:roles", "every non-empty cell of every interpreted sheet has a role", "raw_cells",
        float((interp.role.astype(str) == "").sum()), 0)
    rec("lossless:values", "values in the store equal the value cells of the raw layer", "values;raw_cells",
        float(value_mismatches(db._load("values"), rc)), 0)

    # ---- concordance
    rec("concordance:valid", "every concordance code is a sector and every sector holds a unit", "concordance_units",
        float(len(db.concordance.validate())), 0)
    return pd.DataFrame(out)
