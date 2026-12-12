"""The Database: one object that answers every question about the stored tables.

Typical use::

    import io_ph
    db = io_ph.open(missing="zero")                                   # reads data/processed
    t  = db.transactions(2018)                          # 240 x 240 published table
    a  = db.coefficients(2018)                          # computed from t
    l  = db.inverse(2018, source="published")           # as PSA printed it
    s  = db.sut(2018); io_d = s.to_io("D")              # supply and use -> model D
    ts = db.series([1994, 2000, 2006, 2018], rule="tolerant")
    ts.transactions(2006)                               # harmonized 2006 table

Design notes
------------
* Parquet files are read on first use and kept in memory, so repeated queries are fast.
* Every returned :class:`~io_ph.matrices.Table` carries ``meta`` with its provenance:
  ``source`` is ``published`` (as printed by PSA), ``computed`` (calculated here from a
  published table), ``derived`` (from supply and use tables) or ``harmonized`` (aggregated
  to the groups of a time series).
* Known data problems of a table are copied into ``meta["warnings"]`` from the issue
  register, so a user sees them next to the numbers.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config
from .build.specs import FINEST_LEVEL
from .matrices import SUT, Table, coefficients, leontief, validate_missing

#: Kinds a user can ask for, with the table kind they read.
FLOW_KINDS = {"total": "transactions", "domestic": "transactions_domestic", "imports": "imports_matrix"}


class Database:
    """Read access to the parquet store written by ``io-ph build``."""

    def __init__(self, path: str | Path | None = None, *, missing: str = "preserve"):
        self.missing = validate_missing(missing)
        self._dash_by_table = None
        self.path = Path(path) if path else config.processed_dir()
        if not (self.path / "tables.parquet").exists():
            raise FileNotFoundError(
                f"No store at {self.path}. Run `io-ph build` first (it reads data/raw/psa and writes data/processed).")
        self._cache: dict[str, pd.DataFrame] = {}
        self._values_by_table: dict[str, pd.DataFrame] | None = None
        self._concordance = None

    # ------------------------------------------------------------------ raw parquet access
    def _load(self, name: str) -> pd.DataFrame:
        if name not in self._cache:
            self._cache[name] = pd.read_parquet(self.path / f"{name}.parquet")
        return self._cache[name]

    @property
    def tables(self) -> pd.DataFrame:
        """Table register: one row per published table."""
        return self._load("tables")

    @property
    def items(self) -> pd.DataFrame:
        """Item register: every row and column item of every table, with its vocabulary."""
        return self._load("items")

    @property
    def sectors(self) -> pd.DataFrame:
        """Sector register: every sector of every published sector list."""
        return self._load("sectors")

    @property
    def vocabulary(self) -> pd.DataFrame:
        """Vocabulary used for non-sector items (copy of concordance/vocabulary.csv)."""
        return self._load("vocabulary")

    @property
    def issues(self) -> pd.DataFrame:
        """Issue register: known problems in the published data."""
        issues = self._load("issues")
        legacy = (issues.issue_id.eq("2018-coefficient-errors") &
                  issues.handling.str.contains("they read as 0", regex=False, na=False))
        if legacy.any():
            # Compatibility with the contributed pre-policy parquet store; a rebuild
            # writes the corrected issue text directly.
            issues = issues.copy()
            issues.loc[legacy, "handling"] = ("Kept as error text with no number; published blocks retain NaN "
                                              "even under the explicit zero policy. The computed coefficients "
                                              "depend on the separate transaction-table dash convention.")
        return issues

    @property
    def checks(self) -> pd.DataFrame:
        """Checks run by the build (identities, published vs computed, aggregation)."""
        return self._load("checks")

    @property
    def files(self) -> pd.DataFrame:
        """Source files with size, checksum and use."""
        return self._load("files")

    @property
    def units(self) -> pd.DataFrame:
        """The cross-year concordance (content units and their sector in each year)."""
        return self._load("concordance_units")

    def raw_cells(self, table_id: str | None = None, file: str | None = None, sheet: str | None = None,
                  role: str | None = None) -> pd.DataFrame:
        """Every stored cell, exactly as in the source spreadsheet, optionally filtered.

        ``table_id`` selects the sheet of a published table; ``file`` / ``sheet`` select any
        sheet; ``role`` keeps only cells with that interpretation (value, row_item, col_item,
        title, corner, separator, residue, classification, not_interpreted).
        """
        rc = self._load("raw_cells")
        m = pd.Series(True, index=rc.index)
        if table_id:
            # The register stores the sheet as an index ("0") or a name ("240_Supply").
            t = self.tables.set_index("table_id").loc[table_id]
            file, sheet_ref = t["file"], str(t["sheet"])
            m &= rc["file"] == file
            m &= (rc["sheet_index"] == int(sheet_ref)) if sheet_ref.isdigit() else (rc["sheet_name"] == sheet_ref)
        elif file:
            m &= rc["file"] == file
        if sheet is not None and not table_id:
            m &= rc["sheet_name"] == sheet
        if role:
            m &= rc["role"] == role
        return rc[m].reset_index(drop=True)

    # ------------------------------------------------------------------ table lookup
    def table_id(self, year: int, kind: str = "transactions", level: int | None = None) -> str:
        """Identifier of a published table; the most detailed level is used when none is given."""
        t = self.tables[(self.tables.year == year) & (self.tables.kind == kind)]
        if t.empty:
            have = sorted(self.tables[self.tables.year == year].kind.unique())
            raise KeyError(f"No published '{kind}' table for {year}. Available kinds for {year}: {have}")
        if level is None:
            level = FINEST_LEVEL.get(year) if FINEST_LEVEL.get(year) in set(t.level) else int(t.level.max())
        t = t[t.level == level]
        if t.empty:
            have = sorted(self.tables[(self.tables.year == year) & (self.tables.kind == kind)].level.unique())
            raise KeyError(f"No '{kind}' table for {year} at level {level}. Available levels: {have}")
        return t.table_id.iloc[0]

    def _values(self, table_id: str) -> pd.DataFrame:
        if self._values_by_table is None:
            v = self._load("values")
            self._values_by_table = {k: g for k, g in v.groupby("table_id", sort=False)}
        return self._values_by_table[table_id]

    def table(self, year: int | None = None, kind: str = "transactions", level: int | None = None,
              table_id: str | None = None) -> Table:
        """A published table as a :class:`Table` (values in the published unit)."""
        tid = table_id or self.table_id(year, kind, level)
        reg = self.tables.set_index("table_id").loc[tid]
        it = self.items[self.items.table_id == tid]
        meta = {"table_id": tid, "source": "published", **{k: reg[k] for k in (
            "year", "level", "kind", "unit", "to_million", "flows", "row_axis", "col_axis",
            "stated_basis", "stated_method", "notes", "title", "file")},
                "missing_policy": self.missing}
        meta["year"], meta["level"] = int(meta["year"]), int(meta["level"])
        meta["to_million"] = None if pd.isna(meta["to_million"]) else float(meta["to_million"])
        meta["warnings"] = self.warnings_for(tid)
        rows, cols = it[it.axis == "row"].copy(), it[it.axis == "col"].copy()
        # Some sheets print no sector names (1990) or no column names (1990, 1994). Fill the
        # empty labels of sector items from the sector register, matching by position, so
        # every exported table is readable. Codes and values are untouched.
        names = self.sectors[(self.sectors.year == meta["year"]) & (self.sectors.level == meta["level"])]
        if len(names):
            by_pos = dict(zip(names.position.astype(int), names.name))
            for d in (rows, cols):
                m = (d.role == "sector") & (d.label.fillna("") == "")
                d.loc[m, "label"] = d.loc[m, "position"].astype(int).map(by_pos).fillna("")
        return Table.from_long(meta, rows, cols, self._values_with_dashes(tid, rows, cols))

    def _values_with_dashes(self, tid, rows, cols):
        """Expose lone dash markers at item crossings, not drawing lines outside the grid.

        The raw layer keeps these as separators. Join coordinates to item positions here
        rather than rewriting the archival or interpreted parquet tables.
        """
        values = self._values(tid)
        if self._dash_by_table is None:
            marks = pd.read_parquet(self.path / "raw_cells.parquet",
                                    columns=["table_id", "row", "col", "text"],
                                    filters=[("role", "==", "separator"), ("value_type", "==", "text")])
            marks = marks[marks.text.fillna("").str.strip().eq("-") & marks.table_id.ne("")]
            self._dash_by_table = dict(tuple(marks.groupby("table_id", sort=False)))
        marks = self._dash_by_table.get(tid)
        if marks is None or marks.empty:
            return values
        r = rows.set_index("src_index")["position"]
        c = cols.set_index("src_index")["position"]
        extra = marks.assign(row_pos=marks.row.map(r), col_pos=marks.col.map(c)).dropna(subset=["row_pos", "col_pos"])
        if extra.empty:
            return values
        extra = extra.rename(columns={"row": "src_row", "col": "src_col", "text": "value_text"})
        extra["row_pos"] = extra.row_pos.astype(int)
        extra["col_pos"] = extra.col_pos.astype(int)
        extra["value"] = np.nan
        keys = ["row_pos", "col_pos"]
        extra = extra.merge(values[keys], on=keys, how="left", indicator=True, validate="one_to_one")
        extra = extra.loc[extra._merge.eq("left_only"), values.columns].copy()
        return pd.concat([values, extra], ignore_index=True) if len(extra) else values

    def warnings_for(self, table_id: str) -> list[str]:
        """Descriptions of the issues registered for a table or for its whole year."""
        reg = self.tables.set_index("table_id").loc[table_id]
        iss = self.issues
        # an issue names one or more tables ("a;b"), or none (then it covers its whole year;
        # year 0 means every year)
        named = iss.table_id.str.split(";").apply(lambda ids: table_id in ids)
        yearwide = (iss.table_id == "") & iss.year.isin([0, reg["year"]])
        return [f"[{r.severity}] {r.title}" for r in iss[named | yearwide].itertuples()]

    # ------------------------------------------------------------------ convenience accessors
    def transactions(self, year: int, level: int | None = None, flows: str = "total") -> Table:
        """Transaction table of a year. ``flows``: total (default), domestic or imports (1990, 1994)."""
        return self.table(year, FLOW_KINDS[flows], level)

    def coefficients(self, year: int, level: int | None = None, source: str = "computed") -> Table:
        """Technical coefficients: ``computed`` from the transaction table, or as ``published``."""
        if source == "published":
            return self.table(year, "coefficients", level)
        if source != "computed":
            raise ValueError("source must be computed or published")
        return coefficients(self.transactions(year, level))

    def inverse(self, year: int, level: int | None = None, source: str = "computed") -> Table:
        """Leontief inverse: ``computed`` from the computed coefficients, or as ``published``."""
        if source == "published":
            return self.table(year, "inverse", level)
        if source != "computed":
            raise ValueError("source must be computed or published")
        return leontief(self.coefficients(year, level, "computed"))

    def sector_list(self, year: int, level: int | None = None) -> pd.DataFrame:
        """Sectors of a published list (default: the most detailed list of the year)."""
        level = level or FINEST_LEVEL[year]
        s = self.sectors
        return s[(s.year == year) & (s.level == level)].sort_values("position").reset_index(drop=True)

    def sut(self, year: int = 2018) -> SUT:
        """Supply and use tables in matrix form.

        Published for 2018 (240 products by 240 industries). For 1994 the make matrix and the
        commodity-by-industry use matrix at 59 sectors form an equivalent pair and are
        returned the same way. No other year has them.
        """
        if year == 2018:
            sup, use = self.table(2018, "supply", 240), self.table(2018, "use", 240)
            V = sup.Z.T                                   # industries x products
            imp_cols = sup.cols[(sup.cols.role != "sector") & (sup.cols.concept.isin(["imports_goods", "imports_services"]))]
            imports = sup.numeric(sup.sector_rows["key"].values, imp_cols["key"].values).sum(axis=1, skipna=False)
        elif year == 1994:
            mk, use = self.table(1994, "make", 59), self.table(1994, "use_commodity_by_industry", 59)
            V = mk.Z                                       # already industries x commodities
            sup = mk
            ic = use.cols[(use.cols.role != "sector") & (use.cols.concept == "imports")]
            imports = (use.numeric(use.sector_rows["key"].values, ic["key"].values).sum(axis=1, skipna=False)
                       * ic["sign"].iloc[0])
        else:
            raise KeyError(f"No supply and use tables for {year}; they exist for 2018 (240) and 1994 (59, make and use).")
        fdc = use.cols[(use.cols.role != "sector") & (use.cols.item_role == "component") & (~use.cols.concept.str.startswith("imports"))]
        fd = use.numeric(use.sector_rows["key"].values, fdc["key"].values)
        fd.columns = list(fdc["concept"])
        var = use.rows[(use.rows.role != "sector") & (use.rows.item_role == "component") & (use.rows.concept != "imported_inputs")]
        va = use.numeric(var["key"].values, use.sector_cols["key"].values)
        va.index = list(var["concept"])
        for name, block in {"V": V, "U": use.Z, "final demand": fd, "imports": imports, "value added": va}.items():
            if not np.isfinite(block.to_numpy(dtype=float)).all():
                raise ValueError(f"{year} SUT {name} contains missing or invalid values; inspect source cells or explicitly choose missing=\"zero\" for blanks/dashes")
        prod = pd.DataFrame({"code": use.sector_rows["code"].values, "name": use.sector_rows["label"].values})
        ind = pd.DataFrame({"code": use.sector_cols["code"].values,
                            "name": (use.sector_cols["label"].values if year == 2018 else use.sector_rows["label"].values)})
        meta = {"table_id": f"{year}_sut", "year": year, "level": int(use.meta["level"]), "unit": use.meta["unit"],
                "to_million": use.meta["to_million"], "source": "published", "missing_policy": self.missing,
                "warnings": sorted(set(self.warnings_for(use.meta["table_id"]) + self.warnings_for(sup.meta["table_id"])))}
        return SUT(V=V.astype(float), U=use.Z.astype(float), fd=fd.astype(float), imports=imports.astype(float),
                   va=va.astype(float), products=prod, industries=ind, meta=meta)

    # ------------------------------------------------------------------ concordance and series
    @property
    def concordance(self):
        """The cross-year concordance as a :class:`~io_ph.harmonize.Concordance`."""
        if self._concordance is None:
            from .harmonize import Concordance
            self._concordance = Concordance(self.units, self.sectors)
        return self._concordance

    def combinations(self) -> pd.DataFrame:
        """Consistent sectors for every combination of years, under both rules."""
        return self._load("combinations")

    def series(self, years, rule: str = "strict"):
        """A stitched time series for the given years (see :class:`~io_ph.series.TimeSeries`)."""
        from .series import TimeSeries
        return TimeSeries(self, years, rule)

    def summary(self) -> dict:
        """Counts that describe the store, for ``io-ph info`` and the API root."""
        t = self.tables
        return {
            "store": str(self.path),
            "years": sorted(int(y) for y in t.year.unique()),
            "tables": int(len(t)),
            "values": int(t.n_values.sum()),
            "raw_cells": int(len(self._load("raw_cells"))),
            "source_files": int(len(self.files)),
            "concordance_units": int(len(self.units)),
            "issues": int(len(self.issues)),
            "checks_failed": int((~self.checks.passed).sum()) if len(self.checks) else 0,
        }


def open(path: str | Path | None = None, *, missing: str = "preserve") -> Database:  # noqa: A001 - mirrors io.open style on purpose
    """Open the store; opt into blank/dash zero-filling with ``missing="zero"``."""
    return Database(path, missing=missing)
