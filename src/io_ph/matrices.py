"""Table objects and the arithmetic of input-output analysis.

This module answers three questions, in this order:

1. How do we hold a published table without losing its layout? -> :class:`Table`
2. How do we get technical coefficients and the Leontief inverse from a transaction table?
   -> :func:`coefficients`, :func:`leontief`
3. How do we turn supply and use tables into a symmetric input-output table?
   -> :class:`SUT` and :meth:`SUT.to_io` (Eurostat models A, B, C and D)

A short reminder of the quantities, stated in words before symbols:

* The transaction table records how much each sector buys from each other sector
  (the intermediate block ``Z``), what final users buy from each sector (final demand
  ``F``), and what each sector pays for labour, capital and taxes (value added ``W``).
* Total output ``x`` of a sector is what it produces. It is the row total of the sector
  (sales to sectors plus sales to final users, minus imports in the competitive tables
  used here) and also the column total (purchases from sectors plus value added).
* A technical coefficient answers "how many pesos of input from sector i does sector j
  use to make one peso of output?": ``a_ij = z_ij / x_j``.
* The Leontief inverse answers "how much must every sector produce, directly and
  indirectly, so that final users receive one more peso of sector j's output?":
  ``L = (I - A)^-1``. For a nonnegative A, the productive case has spectral radius
  less than one; column sums below one are sufficient, not necessary. Invertibility
  alone does not establish productivity.

Concrete case where the arithmetic works: for every PSA table from 1994 to 2018, the
coefficients and inverses computed here equal the published ones up to rounding (checked by
the build). Case where it fails: the 1990 tables, whose total output column is empty; there
the coefficients cannot be computed and the functions return NaN for the affected columns.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

MISSING_POLICIES = ("preserve", "zero")


def validate_missing(missing: str) -> str:
    if missing not in MISSING_POLICIES:
        raise ValueError(f"missing must be one of {MISSING_POLICIES}")
    return missing


ITEM_COLUMNS = ["position", "code", "label", "role", "concept", "series_concept", "item_role", "sign"]


def _keys(items: pd.DataFrame) -> pd.Series:
    """Unique, readable key for each item: its code, or its label when it has no code.

    The 2018 tables print no codes for final demand columns ("Household Final Consumption
    Expenditure" has an empty code cell), so the label is used there. When two items would
    get the same key, the later one receives ``#position`` to stay unique.
    """
    k = items["code"].where(items["code"].astype(str).str.len() > 0, items["label"])
    k = k.where(k.astype(str).str.len() > 0, "pos" + items["position"].astype(str))
    dup = k.duplicated(keep="first")
    k = k.where(~dup, k + "#" + items["position"].astype(str))
    return k.astype(str)


@dataclass
class Table:
    """A table in the layout PSA prints, with its row and column dictionaries.

    Attributes
    ----------
    meta : dict
        Identity and provenance: ``table_id``, ``year``, ``level``, ``kind``, ``unit``,
        ``to_million``, ``source`` ("published", "computed", "harmonized" or "derived"),
        and free-text ``notes`` / ``warnings``.
    rows, cols : DataFrame
        One record per row / column item, in printed order, with ``position``, ``code``,
        ``label``, ``role`` ("sector" or "other"), the vocabulary columns ``concept``,
        ``series_concept``, ``item_role`` and ``sign``, and a unique ``key``.
    data : DataFrame
        Numbers indexed by row key and column key. Blanks and nonnumeric cells are NaN.
        Block accessors preserve NaN by default; opt into the published blank/dash
        zero convention with ``missing="zero"``. Errors and other text remain NaN.
    text : DataFrame or None
        Text that was printed in a number position (``row_key``, ``col_key``, ``text``).
    """

    meta: dict
    rows: pd.DataFrame
    cols: pd.DataFrame
    data: pd.DataFrame
    text: pd.DataFrame | None = None

    # ------------------------------------------------------------------ construction
    @classmethod
    def from_long(cls, meta: dict, rows: pd.DataFrame, cols: pd.DataFrame, values: pd.DataFrame) -> "Table":
        """Build a table from the item dictionaries and long values (row_pos, col_pos, value)."""
        rows = rows.sort_values("position").reset_index(drop=True).copy()
        cols = cols.sort_values("position").reset_index(drop=True).copy()
        for d in (rows, cols):
            for c in ITEM_COLUMNS:
                if c not in d:
                    d[c] = "" if c not in ("position", "sign") else (1 if c == "sign" else 0)
            d["key"] = _keys(d)
        grid = values.pivot(index="row_pos", columns="col_pos", values="value")
        grid = grid.reindex(index=rows["position"], columns=cols["position"])
        grid.index = pd.Index(rows["key"], name="row")
        grid.columns = pd.Index(cols["key"], name="col")
        txt = values[values["value_text"].notna()] if "value_text" in values else values.iloc[0:0]
        text = None
        if len(txt):
            rk = dict(zip(rows["position"], rows["key"]))
            ck = dict(zip(cols["position"], cols["key"]))
            text = pd.DataFrame({"row_key": txt["row_pos"].map(rk), "col_key": txt["col_pos"].map(ck),
                                 "text": txt["value_text"]})
        return cls(meta=dict(meta), rows=rows, cols=cols, data=grid.astype(float), text=text)

    # ------------------------------------------------------------------ item masks
    @property
    def sector_rows(self) -> pd.DataFrame:
        """Row items that are sectors."""
        return self.rows[self.rows.role == "sector"]

    @property
    def sector_cols(self) -> pd.DataFrame:
        """Column items that are sectors."""
        return self.cols[self.cols.role == "sector"]

    @property
    def sectors(self) -> pd.DataFrame:
        """Sector list of the table (code, name) taken from the rows."""
        r = self.sector_rows
        return pd.DataFrame({"key": r["key"].values, "code": r["code"].values, "name": r["label"].values})

    def numeric(self, row_keys=None, col_keys=None, *, missing: str | None = None) -> pd.DataFrame:
        """Numeric view; never overwrite the stored grid or coerce error/other text to zero.

        ``zero`` explicitly treats blank and single-dash cells of *published* tables as
        structural zeros. It is an analytical assumption, not a correction to PSA data.
        Missing derived/computed cells are never filled by this policy.
        """
        policy = validate_missing(self.meta.get("missing_policy", "preserve") if missing is None else missing)
        r = self.data.index if row_keys is None else row_keys
        c = self.data.columns if col_keys is None else col_keys
        block = self.data.loc[r, c].copy()
        if policy != "zero" or self.meta.get("source") != "published":
            return block
        filled = block.fillna(0.0)
        if self.text is not None:
            for cell in self.text.itertuples(index=False):
                if cell.row_key in block.index and cell.col_key in block.columns:
                    if str(cell.text).strip() != "-" and pd.isna(block.at[cell.row_key, cell.col_key]):
                        filled.at[cell.row_key, cell.col_key] = np.nan
        return filled

    def _block(self, row_mask, col_mask) -> pd.DataFrame:
        return self.numeric(self.rows.loc[row_mask, "key"].values,
                            self.cols.loc[col_mask, "key"].values)


    # ------------------------------------------------------------------ blocks
    @property
    def Z(self) -> pd.DataFrame:
        """Sector x sector block (intermediate flows, coefficients or inverse, by kind)."""
        return self._block(self.rows.role == "sector", self.cols.role == "sector")

    @property
    def F(self) -> pd.DataFrame:
        """Sector rows x non-sector columns (final demand, totals and indicators, as printed)."""
        return self._block(self.rows.role == "sector", self.cols.role != "sector")

    @property
    def W(self) -> pd.DataFrame:
        """Non-sector rows x sector columns (value added, totals and indicators, as printed)."""
        return self._block(self.rows.role != "sector", self.cols.role == "sector")

    @property
    def corner(self) -> pd.DataFrame:
        """Non-sector rows x non-sector columns (for example total input of final demand)."""
        return self._block(self.rows.role != "sector", self.cols.role != "sector")

    def col_by_concept(self, concept: str) -> pd.Series | None:
        """First non-sector column with the given concept, over sector rows (None if absent)."""
        c = self.cols[(self.cols.role != "sector") & (self.cols.concept == concept)]
        if c.empty:
            return None
        return self.data.loc[self.sector_rows["key"].values, c["key"].iloc[0]]

    def row_by_concept(self, concept: str) -> pd.Series | None:
        """First non-sector row with the given concept, over sector columns (None if absent)."""
        r = self.rows[(self.rows.role != "sector") & (self.rows.concept == concept)]
        if r.empty:
            return None
        return self.data.loc[r["key"].iloc[0], self.sector_cols["key"].values]

    @property
    def x(self) -> pd.Series:
        """Total output of each sector.

        Taken from the total output column when it is printed and complete; otherwise from
        the total input row (the two are equal in every balanced PSA table). Indexed by the
        sector column keys, so it lines up with the columns of ``Z``.
        """
        to = self.col_by_concept("total_output")
        ti = self.row_by_concept("total_input")
        keys_c = self.sector_cols["key"].values
        if to is not None and to.notna().all() and (to != 0).any():
            # rows and columns list the same sectors in the same order
            return pd.Series(to.values, index=keys_c, name="x")
        if ti is not None:
            fallback = pd.Series(ti.values, index=keys_c, name="x")
            if to is not None:
                primary = pd.Series(to.values, index=keys_c, name="x")
                return primary.combine_first(fallback)
            return fallback
        return pd.Series(to.values if to is not None else np.nan, index=keys_c, name="x")

    # ------------------------------------------------------------------ conversions
    def in_million(self) -> "Table":
        """Copy with flows converted to million pesos (ratio tables are returned unchanged)."""
        f = self.meta.get("to_million")
        if not f or f == 1.0:
            return self
        t = Table(meta={**self.meta, "unit": "million pesos", "to_million": 1.0},
                  rows=self.rows.copy(), cols=self.cols.copy(), data=self.data * f, text=self.text)
        return t

    def to_wide(self, labels: bool = True, *, include_text: bool = False) -> pd.DataFrame:
        """The table as printed: rows by columns, with keys and labels as headers.

        With ``labels=True`` both axes carry a two-level header ``(key, label)``; read such a
        CSV back with ``pd.read_csv(path, header=[0, 1], index_col=[0, 1])``.
        Set ``include_text=True`` to overlay text markers; the default is numeric only.
        """
        d = self.data.copy()
        if include_text and self.text is not None and not self.text.empty:
            d = d.astype(object)
            for cell in self.text.itertuples(index=False):
                d.at[cell.row_key, cell.col_key] = cell.text
        if labels:
            d.index = pd.MultiIndex.from_arrays([self.rows["key"], self.rows["label"]], names=["key", "label"])
            d.columns = pd.MultiIndex.from_arrays([self.cols["key"], self.cols["label"]], names=["key", "label"])
        return d

    def long(self) -> pd.DataFrame:
        """One record per non-blank cell with full row and column descriptions (tidy format)."""
        d = self.data.copy()
        d.index.name, d.columns.name = "row", "col"   # computed tables may have lost these names
        s = d.stack(future_stack=True).dropna().rename("value").reset_index()
        if self.text is not None and not self.text.empty:
            txt = self.text.rename(columns={"row_key": "row", "col_key": "col", "text": "value_text"})
            s = s.merge(txt[["row", "col", "value_text"]], on=["row", "col"], how="outer", validate="one_to_one")
        else:
            s["value_text"] = None
        r = self.rows.set_index("key")[["code", "label", "role", "concept"]].add_prefix("row_")
        c = self.cols.set_index("key")[["code", "label", "role", "concept"]].add_prefix("col_")
        s = s.merge(r, left_on="row", right_index=True).merge(c, left_on="col", right_index=True)
        s = s.rename(columns={"row": "row_key", "col": "col_key"})
        for k in ("table_id", "year", "level", "kind", "source", "unit"):
            s.insert(0, k, self.meta.get(k))
        return s

    def __repr__(self) -> str:  # pragma: no cover - convenience only
        m = self.meta
        return (f"<Table {m.get('table_id', '')} year={m.get('year')} level={m.get('level')} "
                f"kind={m.get('kind')} source={m.get('source')} {self.data.shape[0]}x{self.data.shape[1]} "
                f"unit={m.get('unit')}>")


# ---------------------------------------------------------------------------
# Coefficients and the Leontief inverse
# ---------------------------------------------------------------------------
def coefficients(t: Table) -> Table:
    """Technical coefficients ``A = Z / x`` and the matching ratio rows for value added.

    Every column of the sector block and of the non-sector rows (value added, totals) is
    divided by the total output of its sector, as PSA does in its coefficient tables. A
    sector with zero or missing output gets NaN, and the table's ``warnings`` say which.
    """
    x = t.x
    keys_c = t.sector_cols["key"].values
    with np.errstate(divide="ignore", invalid="ignore"):
        div = x.replace(0, np.nan)
        A = t.Z.div(div.values, axis=1)
        R = t.W.div(div.values, axis=1)
    # A sector with zero output and no inputs is absent from the economy that year: its
    # coefficients are 0, which keeps the inverse computable. A sector with zero output but
    # some inputs is inconsistent (1990): its coefficients stay NaN so the inverse refuses.
    absent = (x.values == 0) & (t.Z.abs().sum(axis=0, skipna=False).values == 0) & (t.W.abs().sum(axis=0, skipna=False).values == 0)
    if absent.any():
        A.loc[:, A.columns[absent]] = 0.0
        R.loc[:, R.columns[absent]] = 0.0
    rows = pd.concat([t.sector_rows, t.rows[t.rows.role != "sector"]], ignore_index=True)
    data = pd.concat([A, R])
    cols = t.sector_cols.reset_index(drop=True)
    data.columns = keys_c
    zero = list(x.index[(x.fillna(0) == 0) & ~absent])
    meta = {**t.meta, "kind": "coefficients", "source": "computed", "unit": "ratio", "to_million": None,
            "table_id": f"{t.meta.get('table_id', '')}:coefficients",
            "warnings": (t.meta.get("warnings", []) + ([f"zero or missing output in {len(zero)} sectors: coefficients set to NaN"] if zero else []))}
    return Table(meta=meta, rows=rows, cols=cols, data=data.astype(float))


def leontief(a: Table) -> Table:
    """Leontief inverse ``L = (I - A)^-1`` of the sector block of a coefficient table.

    Raises ``ValueError`` when the coefficients contain NaN (for example 1990), because an
    inverse of an incomplete matrix would look valid while being meaningless.
    """
    # Read the sector block without turning blanks into zeros: in a computed coefficient
    # table, NaN means "could not be computed", not "zero".
    A = a.data.loc[a.sector_rows["key"].values, a.sector_cols["key"].values]
    if not np.isfinite(A.values).all():
        hint = ""
        if a.meta.get("missing_policy", "preserve") != "zero":
            # The usual cause under the default policy: published blanks or single dashes.
            hint = (' If the missing cells are published blanks or single dashes, open the store with missing="zero"'
                    ' (command line: io-ph --missing zero ...). Excel errors, other text and missing output are never filled.')
        raise ValueError("coefficients contain non-finite values (missing or invalid output); the inverse cannot be computed."
                         + hint)
    n = A.shape[0]
    L = np.linalg.solve(np.eye(n) - A.values, np.eye(n))
    data = pd.DataFrame(L, index=A.index, columns=A.columns)
    meta = {**a.meta, "kind": "inverse", "source": "computed", "unit": "ratio", "to_million": None,
            "table_id": f"{a.meta.get('table_id', '').replace(':coefficients', '')}:inverse"}
    return Table(meta=meta, rows=a.sector_rows.reset_index(drop=True), cols=a.sector_cols.reset_index(drop=True),
                 data=data)


def output_multipliers(inv: Table) -> pd.Series:
    """Column sums of the Leontief inverse: total output in all sectors per peso of final demand."""
    return inv.Z.sum(axis=0, skipna=False).rename("output_multiplier")


# ---------------------------------------------------------------------------
# Assembling a balanced table from blocks (used by SUT transformations and time series)
# ---------------------------------------------------------------------------
def assemble(meta: dict, sector_keys: list[str], sector_labels: list[str], Z: np.ndarray,
             fd: pd.DataFrame, imports: np.ndarray | None, va: pd.DataFrame,
             sector_codes: list[str] | None = None) -> Table:
    """Build a table in the standard layout from its blocks, computing every total.

    Parameters
    ----------
    Z : (n, n) array            intermediate flows
    fd : DataFrame (n, k)       final demand components, columns named by concept
    imports : (n,) array        imports as positive numbers (subtracted to reach output)
    va : DataFrame (m, n)       value added components, index named by concept

    The layout is: sectors, then value added rows, then ``intermediate_inputs_total``,
    ``value_added_total`` and ``total_input`` rows; sectors, then final demand columns, then
    ``imports`` (positive, subtracted), ``intermediate_demand_total``, ``final_demand_gross``
    and ``total_output`` columns. Totals are computed, never copied, so the table is
    balanced by construction exactly when total input equals total output.
    """
    n = len(sector_keys)
    codes = sector_codes or sector_keys
    tid = Z.sum(axis=1)
    fdg = fd.values.sum(axis=1) if fd.shape[1] else np.zeros(n)
    imp = np.zeros(n) if imports is None else np.asarray(imports, float)
    to = tid + fdg - imp
    tii = Z.sum(axis=0)
    vat = va.values.sum(axis=0) if va.shape[0] else np.zeros(n)
    ti = tii + vat

    def items(keys, labels, roles, concepts, item_roles, codes_):
        return pd.DataFrame({"position": range(1, len(keys) + 1), "code": codes_, "label": labels, "role": roles,
                             "concept": concepts, "series_concept": [c if r == "component" else "" for c, r in zip(concepts, item_roles)],
                             "item_role": item_roles, "sign": 1, "key": keys})

    fd_names = list(fd.columns)
    col_keys = sector_keys + fd_names + ["imports", "intermediate_demand_total", "final_demand_gross", "total_output"]
    cols = items(col_keys, sector_labels + fd_names + ["imports (positive, subtracted)", "total intermediate demand",
                                                      "final demand excluding imports", "total output"],
                 ["sector"] * n + ["other"] * (len(fd_names) + 4),
                 ["sector"] * n + fd_names + ["imports", "intermediate_demand_total", "final_demand_gross", "total_output"],
                 ["sector"] * n + ["component"] * (len(fd_names) + 1) + ["total"] * 3,
                 list(codes) + fd_names + ["imports", "intermediate_demand_total", "final_demand_gross", "total_output"])
    va_names = list(va.index)
    row_keys = sector_keys + va_names + ["intermediate_inputs_total", "value_added_total", "total_input"]
    rows = items(row_keys, sector_labels + va_names + ["total intermediate inputs", "total value added", "total input"],
                 ["sector"] * n + ["other"] * (len(va_names) + 3),
                 ["sector"] * n + va_names + ["intermediate_inputs_total", "value_added_total", "total_input"],
                 ["sector"] * n + ["component"] * len(va_names) + ["total"] * 3,
                 list(codes) + va_names + ["intermediate_inputs_total", "value_added_total", "total_input"])
    data = pd.DataFrame(np.nan, index=row_keys, columns=col_keys)
    data.iloc[:n, :n] = Z
    for j, c in enumerate(fd_names):
        data.iloc[:n, n + j] = fd[c].values
    data.loc[sector_keys, "imports"] = imp
    data.loc[sector_keys, "intermediate_demand_total"] = tid
    data.loc[sector_keys, "final_demand_gross"] = fdg
    data.loc[sector_keys, "total_output"] = to
    for i, r in enumerate(va_names):
        data.loc[r, sector_keys] = va.values[i]
    data.loc["intermediate_inputs_total", sector_keys] = tii
    data.loc["value_added_total", sector_keys] = vat
    data.loc["total_input", sector_keys] = ti
    # final demand columns also get their column totals in the total rows
    for c in fd_names + ["imports", "intermediate_demand_total", "final_demand_gross", "total_output"]:
        data.loc["intermediate_inputs_total", c] = data.loc[sector_keys, c].sum()
    data.index.name, data.columns.name = "row", "col"
    rows.index = range(len(rows)); cols.index = range(len(cols))
    gap = float(np.nanmax(np.abs(ti - to))) if n else 0.0
    meta = {**meta, "balance_gap_max": gap}
    return Table(meta=meta, rows=rows, cols=cols, data=data.astype(float))


# ---------------------------------------------------------------------------
# Supply and use tables
# ---------------------------------------------------------------------------
@dataclass
class SUT:
    """Supply and use tables in matrix form.

    Attributes
    ----------
    V : DataFrame (industries x products)   make matrix: output of each industry by product
                                           (the transpose of PSA's 2018 supply table)
    U : DataFrame (products x industries)  intermediate use
    fd : DataFrame (products x k)          final use components, columns named by concept
    imports : Series (products)            imports, positive
    va : DataFrame (m x industries)        value added components, index named by concept
    products, industries : DataFrame       code and name of each
    meta : dict
    """

    V: pd.DataFrame
    U: pd.DataFrame
    fd: pd.DataFrame
    imports: pd.Series
    va: pd.DataFrame
    products: pd.DataFrame
    industries: pd.DataFrame
    meta: dict = field(default_factory=dict)

    @property
    def q(self) -> np.ndarray:
        """Domestic output of each product (column sums of the make matrix)."""
        return self.V.values.sum(axis=0)

    @property
    def g(self) -> np.ndarray:
        """Output of each industry (row sums of the make matrix)."""
        return self.V.values.sum(axis=1)

    def product_balance(self) -> pd.Series:
        """Supply minus use for each product: q + imports - (intermediate use + final use).

        Zero (up to rounding) in a balanced pair of tables.
        """
        use = self.U.values.sum(axis=1) + self.fd.values.sum(axis=1)
        return pd.Series(self.q + self.imports.values - use, index=self.U.index, name="supply_minus_use")

    def to_io(self, model: str = "D") -> Table:
        """Symmetric input-output table from the supply and use tables.

        The question each model answers is "whose technology does a product carry when it
        is made by an industry that mainly makes something else?":

        * ``A`` product x product, product technology: a product has the same input
          structure whichever industry makes it. ``Z = U (V')^-1 q^``. Can give negative
          entries (2018: thousands of them).
        * ``B`` product x product, industry technology: every product made by an industry
          has that industry's input structure. ``Z = U g^-1 V``.
        * ``C`` industry x industry, fixed industry sales structure: each industry sells its
          output in its own fixed pattern. ``Z = g^ (V')^-1 U``.
        * ``D`` industry x industry, fixed product sales structure: a product is sold in the
          same pattern whichever industry makes it. ``Z = V q^-1 U``. PSA's 2018 table is
          exactly this model.

        (``x^`` is a diagonal matrix with x on its diagonal; ``'`` is the transpose.)
        """
        model = model.upper()
        V, U = self.V.values, self.U.values
        q, g = self.q, self.g
        F, m, W = self.fd.values, self.imports.values, self.va.values
        if not all(np.isfinite(v).all() for v in (V, U, F, m, W)):
            raise ValueError("SUT contains missing or invalid values; a transformation requires finite inputs")
        with np.errstate(divide="ignore", invalid="ignore"):
            qi = np.where(q != 0, 1.0 / q, 0.0)
            gi = np.where(g != 0, 1.0 / g, 0.0)
        if model == "D":
            D = V * qi[None, :]                     # market shares, industry x product
            Z, Fo, mo, Wo = D @ U, D @ F, D @ m, W
            axis, sec = "industry", self.industries
        elif model == "C":
            Cinv = np.diag(g) @ np.linalg.inv(V.T)  # (V' g^-1)^-1
            Z, Fo, mo, Wo = Cinv @ U, Cinv @ F, Cinv @ m, W
            axis, sec = "industry", self.industries
        elif model == "B":
            T = gi[:, None] * V                     # g^-1 V: industry x product
            Z, Fo, mo, Wo = U @ T, F, m, W @ T
            axis, sec = "product", self.products
        elif model == "A":
            T = np.linalg.inv(V.T) * q[None, :]     # (V')^-1 q^
            Z, Fo, mo, Wo = U @ T, F, m, W @ T
            axis, sec = "product", self.products
        else:
            raise ValueError("model must be one of A, B, C, D")
        meta = {**self.meta, "kind": "transactions", "source": "derived", "model": model,
                "row_axis": axis, "col_axis": axis,
                "table_id": f"{self.meta.get('table_id', 'sut')}:model_{model}",
                "notes": f"Derived from the supply and use tables with Eurostat model {model}."}
        fd = pd.DataFrame(Fo, columns=self.fd.columns)
        va = pd.DataFrame(Wo, index=self.va.index)
        t = assemble(meta, list(sec["code"]), list(sec["name"]), Z, fd, mo, va, list(sec["code"]))
        t.meta["negative_cells"] = int((Z < -1e-9).sum())
        return t
