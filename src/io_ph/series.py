"""Stitched time series: several years summed into the same groups.

What a time series is here
--------------------------
A :class:`TimeSeries` is a choice of years plus a rule (``strict`` or ``tolerant``). The
concordance turns that choice into groups (see :mod:`io_ph.harmonize`). Each year's most
detailed published transaction table is then summed into those groups, and its final
demand columns and value added rows are mapped to a short standard list that every year
can provide:

* final demand: household consumption, government consumption, gross fixed capital
  formation (all asset types together), changes in inventories with valuables, exports, and
  imports (shown as positive numbers that are subtracted);
* value added: compensation of employees, gross operating surplus (depreciation plus
  operating surplus where a year prints them apart), and net taxes on production.

All values are converted to million pesos. Totals are computed from the parts, and the
difference between the computed total output and the published total output is kept in
``meta["output_gap_max"]`` so that problems in a source table are visible.

The arithmetic, in words then in symbols
----------------------------------------
Summing sectors into groups means adding the rows of the sectors in a group and adding their
columns. With ``S`` the aggregation matrix of a year (one row per group, a 1 where a sector
belongs to the group): intermediate flows ``Z* = S Z S'``, final demand ``F* = S F``, value
added ``W* = W S'``, output ``x* = S x``. Coefficients and the Leontief inverse are then
computed from ``Z*`` and ``x*``. Adding coefficients or inverses directly would be wrong,
because a coefficient is a ratio and ratios do not add.

Case where this works: 1994, 2000, 2006 and 2018 all balance, so their harmonized tables
balance too (total input equals total output in every group). Case where it fails: 1990,
whose total output and final demand columns are empty; its harmonized table is produced
but carries warnings and cannot be used for coefficients.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .build.vocab import SERIES_FINAL_DEMAND, SERIES_VALUE_ADDED
from .harmonize import FINEST
from .matrices import SUT, Table, assemble, coefficients, leontief


class TimeSeries:
    """Every chosen year summed into the same groups.

    Parameters
    ----------
    db : Database
    years : iterable of int     for example ``[1994, 2000, 2006, 2018]``
    rule : str                  ``strict`` (exact sums only) or ``tolerant`` (small activities
                                that moved between sectors stay in their old sector)
    """

    def __init__(self, db, years, rule: str = "strict"):
        self.db = db
        self.years = sorted(set(int(y) for y in years))
        if len(self.years) < 1:
            raise ValueError("give at least one year")
        self.rule = rule
        self.grouping = db.concordance.groups(self.years, rule)
        self.groups = self.grouping.groups
        self.mapping = self.grouping.mapping
        self.name = f"{'-'.join(map(str, self.years))}_{rule}"
        self._cache: dict = {}

    def __repr__(self) -> str:  # pragma: no cover
        return f"<TimeSeries years={self.years} rule={self.rule} groups={len(self.groups)}>"

    # ------------------------------------------------------------------ yearly tables
    def _check_year(self, year: int):
        if year not in self.years:
            raise KeyError(f"{year} is not in this series {self.years}")

    def transactions(self, year: int) -> Table:
        """Harmonized transaction table of one year, in million pesos."""
        self._check_year(year)
        key = ("transactions", year)
        if key in self._cache:
            return self._cache[key]
        t = self.db.transactions(year, FINEST[year])
        f = t.meta.get("to_million") or 1.0
        S = self.grouping.S(year).values                 # groups x sectors, in sector order
        Z = t.Z.values                                    # sectors x sectors, in printed order
        cols, rows = t.cols, t.rows
        # Final demand: component columns mapped to the standard list, with the sign that
        # makes imports positive.
        Fc = cols[(cols.role != "sector") & (cols.item_role == "component") & cols.series_concept.isin(SERIES_FINAL_DEMAND)]
        Fnat = t.numeric(t.sector_rows["key"].values, Fc["key"].values)
        Fstd = pd.DataFrame(0.0, index=range(len(Fnat)), columns=SERIES_FINAL_DEMAND)
        for (_, c), colvals in zip(Fc.iterrows(), Fnat.T.values):
            Fstd[c["series_concept"]] += colvals * c["sign"]
        # Value added: component rows mapped to the standard list.
        Wr = rows[(rows.role != "sector") & (rows.item_role == "component") & rows.series_concept.isin(SERIES_VALUE_ADDED)]
        Wnat = t.numeric(Wr["key"].values, t.sector_cols["key"].values)
        Wstd = pd.DataFrame(0.0, index=SERIES_VALUE_ADDED, columns=range(Wnat.shape[1]))
        for (_, r), rowvals in zip(Wr.iterrows(), Wnat.values):
            Wstd.loc[r["series_concept"]] += rowvals * r["sign"]
        # A year that prints neither total output nor total input (1990) cannot give a
        # meaningful output vector; remember that so coefficients refuse to compute instead
        # of returning numbers that look valid.
        to, ti = t.col_by_concept("total_output"), t.row_by_concept("total_input")
        output_missing = not np.isfinite(t.x.to_numpy()).all() or (
            year == 1990 and all(v is None or not v.dropna().ne(0).any() for v in (to, ti)))
        for name, block in {"Z": Z, "final demand": Fnat, "value added": Wnat}.items():
            if not np.isfinite(np.asarray(block, dtype=float)).all():
                raise ValueError(f'{year} {name} contains missing or invalid values; inspect source cells or explicitly choose missing="zero" for blanks/dashes')
        imports = Fstd.pop("imports").values
        Zs = S @ Z @ S.T * f
        Fs = pd.DataFrame(S @ Fstd.values * f, columns=list(Fstd.columns))
        Ws = pd.DataFrame(Wstd.values @ S.T * f, index=SERIES_VALUE_ADDED)
        ms = S @ imports * f
        gids = list(self.groups.group_id)
        meta = {"table_id": f"series:{self.name}:{year}:transactions", "year": year, "level": len(gids),
                "kind": "transactions", "source": "harmonized", "unit": "million pesos", "to_million": 1.0,
                "years": self.years, "rule": self.rule, "source_table": t.meta["table_id"],
                "warnings": list(t.meta.get("warnings", [])), "output_missing": output_missing,
                "stated_basis": t.meta.get("stated_basis", ""), "row_axis": t.meta.get("row_axis", ""),
                "col_axis": t.meta.get("col_axis", ""), "price_adjusted": False, "missing_policy": t.meta.get("missing_policy", "preserve")}
        if self.rule == "tolerant":
            meta["warnings"].append("Tolerant grouping ignores selected content links; the size of misclassification is not estimated.")
        if output_missing:
            meta["warnings"].append("Incomplete source: harmonized transactions are for inspection only; panel values are missing.")
        out = assemble(meta, gids, list(self.groups.label), Zs, Fs, ms, Ws, gids)
        # Compare the computed total output with the published one, summed into groups.
        x_pub = S @ t.x.values * f if not output_missing else np.full(len(gids), np.nan)
        x_new = out.data.loc[gids, "total_output"].values
        gap = float(np.max(np.abs(x_new - x_pub))) if len(gids) and not output_missing else None
        out.meta["output_gap_max"] = gap
        if gap is not None and gap > 1e-6 * max(1.0, float(np.abs(x_pub).max())):
            out.meta["warnings"].append(
                f"computed total output differs from the published total output by up to {gap:,.3f} million pesos")
        if out.meta["balance_gap_max"] > 1e-6 * max(1.0, float(np.abs(x_new).max())):
            out.meta["warnings"].append(
                f"total input differs from total output by up to {out.meta['balance_gap_max']:,.3f} million pesos")
        self._cache[key] = out
        return out

    def coefficients(self, year: int) -> Table:
        """Technical coefficients of the harmonized table of one year.

        Raises ``ValueError`` for a year whose source table prints neither total output nor
        total input (1990): the coefficients would look valid while being wrong.
        """
        t = self.transactions(year)
        if t.meta.get("output_missing"):
            raise ValueError(f"{year}: the source table prints neither total output nor total input, so "
                             "coefficients cannot be computed (see the issue register)")
        return coefficients(t)

    def inverse(self, year: int) -> Table:
        """Leontief inverse of the harmonized coefficients of one year."""
        return leontief(self.coefficients(year))

    def sut(self, year: int = 2018) -> SUT:
        """Supply and use tables summed into the groups (only 2018 has them at the finest level)."""
        self._check_year(year)
        if year != 2018:
            raise KeyError("Harmonized supply and use tables exist only for 2018 (the 1994 pair is at 59 sectors, "
                           "while the concordance works on the 229-sector list).")
        s = self.db.sut(2018)
        S = self.grouping.S(2018).values
        gids = list(self.groups.group_id)
        sec = pd.DataFrame({"code": gids, "name": list(self.groups.label)})
        f = s.meta.get("to_million") or 1.0
        return SUT(V=pd.DataFrame(S @ s.V.values @ S.T * f, index=gids, columns=gids),
                   U=pd.DataFrame(S @ s.U.values @ S.T * f, index=gids, columns=gids),
                   fd=pd.DataFrame(S @ s.fd.values * f, index=gids, columns=s.fd.columns),
                   imports=pd.Series(S @ s.imports.values * f, index=gids),
                   va=pd.DataFrame(s.va.values @ S.T * f, index=s.va.index, columns=gids),
                   products=sec, industries=sec,
                   meta={**s.meta, "source": "harmonized", "years": self.years, "rule": self.rule,
                         "table_id": f"series:{self.name}:2018:sut"})

    # ------------------------------------------------------------------ panels across years
    def panel(self, measure: str = "total_output") -> pd.DataFrame:
        """One measure for every group (rows) and year (columns).

        ``measure`` is a column of the harmonized table (``total_output``,
        ``intermediate_demand_total``, ``final_demand_gross``, a final demand concept such as
        ``household_consumption``, or ``imports``) or a row (``compensation``, ``gos``,
        ``net_taxes``, ``value_added_total``, ``intermediate_inputs_total``, ``total_input``).
        """
        out = {}
        for y in self.years:
            t = self.transactions(y)
            gids = list(self.groups.group_id)
            if measure in t.data.columns:
                out[y] = t.data.loc[gids, measure].values
            elif measure in t.data.index:
                out[y] = t.data.loc[measure, gids].values
            else:
                raise KeyError(f"unknown measure '{measure}'")
            if t.meta.get("output_missing"):
                out[y] = np.full(len(gids), np.nan)
        p = pd.DataFrame(out, index=pd.Index(self.groups.group_id, name="group_id"))
        p.insert(0, "label", list(self.groups.label))
        return p

    def long(self, kind: str = "transactions") -> pd.DataFrame:
        """All years of one kind (transactions, coefficients or inverse) in tidy format."""
        get = {"transactions": self.transactions, "coefficients": self.coefficients, "inverse": self.inverse}[kind]
        return pd.concat([get(y).long() for y in self.years], ignore_index=True)

    def warnings(self) -> dict:
        """Warnings of every year's harmonized transaction table."""
        return {y: self.transactions(y).meta.get("warnings", []) for y in self.years}

    # ------------------------------------------------------------------ export
    def export(self, folder: str | Path, fmt: str = "csv",
               kinds=("transactions", "coefficients", "inverse")) -> list[Path]:
        """Write the whole series to a folder: groups, mapping, one file per year and kind,
        panels of the main measures, and a ``series.json`` description.

        Years whose coefficients cannot be computed (1990) are skipped for coefficients and
        inverse, and the reason is written to ``series.json``.
        """
        from .export import write_frame, write_table
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        written = [write_frame(self.groups, folder / f"groups.{fmt}", fmt),
                   write_frame(self.mapping, folder / f"mapping.{fmt}", fmt)]
        skipped = {}
        for kind in kinds:
            for y in self.years:
                try:
                    t = {"transactions": self.transactions, "coefficients": self.coefficients,
                         "inverse": self.inverse}[kind](y)
                except ValueError as exc:
                    skipped[f"{kind}_{y}"] = str(exc)
                    continue
                written.append(write_table(t, folder / f"{kind}_{y}.{fmt}", fmt))
        for m in ("total_output", "value_added_total", "compensation", "gos", "net_taxes",
                  "household_consumption", "government_consumption", "gfcf", "inventories_valuables",
                  "exports", "imports"):
            written.append(write_frame(self.panel(m).reset_index(), folder / f"panel_{m}.{fmt}", fmt))
        desc = {"years": self.years, "rule": self.rule, "groups": len(self.groups),
                "unit": "million pesos", "warnings": {str(k): v for k, v in self.warnings().items()},
                "skipped": skipped,
                "final_demand_concepts": SERIES_FINAL_DEMAND, "value_added_concepts": SERIES_VALUE_ADDED}
        p = folder / "series.json"
        p.write_text(json.dumps(desc, indent=2))
        written.append(p)
        return written
