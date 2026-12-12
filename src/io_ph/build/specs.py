"""Layout specifications of every PSA table that io-ph interprets.

Why this file exists
--------------------
The PSA files do not share one layout. The 1990 and 1994 files are old Lotus sheets
converted to Excel, with codes in column B and descriptions in column D; the 2000 files
have one header row; the 2006 files have a code row and a name row; the 2018 files start
at row 9. A generic reader cannot guess where the matrix starts, so each table gets a
small hand-written specification that says where its codes, names and numbers are.

Coordinates are 0-based (the first row and the first column of a sheet are 0).

How a specification is read
---------------------------
* ``code_row``        row that holds the column codes;
* ``name_row``        row that holds the column names (``None`` when there is none);
* ``row_code_col``    column that holds the row codes;
* ``row_label_col``   column that holds the row names (``None`` when there is none);
* ``first_row`` / ``first_col``  first row / column of numbers;
* ``n_sector_rows`` / ``n_sector_cols``  how many of the rows / columns are sectors. Rows
  and columns after these are totals, final demand, primary inputs or indicators.

Everything else about a table that the files state (unit, price basis, method) is kept
in the same record, so that the table register in the parquet store can show it next to
the data.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Vocabulary used in the specifications
# ---------------------------------------------------------------------------
#: Table kinds. The same names are used by the query layer and the CLI.
KINDS = {
    "transactions": "Transaction table with total flows (imports included in the flows; imports appear as a final demand column).",
    "transactions_domestic": "Transaction table with domestic flows only (non-competitive imports).",
    "imports_matrix": "Imported intermediate and final use by product.",
    "make": "Make matrix: output of each industry (rows) by product (columns).",
    "use_commodity_by_industry": "Use matrix: products (rows) used by industries (columns).",
    "coefficients": "Technical coefficients as published.",
    "coefficients_commodity_by_industry": "Technical coefficients of the product-by-industry use matrix as published.",
    "inverse": "Leontief inverse as published.",
    "supply": "Supply table: products (rows) by industries (columns), plus imports.",
    "use": "Use table of the supply and use tables: products (rows) by industries (columns), plus final uses and value added.",
}


@dataclass(frozen=True)
class TableSpec:
    """Where one published table sits in its file, and what the file says about it."""

    year: int
    level: int          # number of sectors in the published table
    kind: str           # one of KINDS
    path: str           # file path relative to data/raw/psa
    sheet: int | str    # sheet index or sheet name
    row_axis: str       # what the rows are: "commodity", "industry", "product" or "not stated"
    col_axis: str
    code_row: int
    name_row: int | None
    row_code_col: int
    row_label_col: int | None
    first_row: int
    first_col: int
    n_sector_rows: int
    n_sector_cols: int
    unit: str = ""              # unit as written in the file
    to_million: float | None = None  # factor that converts values to million pesos; None for ratios
    flows: str = "total"        # "total", "domestic", "imports", "ratio", "make", "supply", "use"
    stated_basis: str = ""      # price basis as written in the file ("" when the file says nothing)
    stated_method: str = ""     # method as written in the file
    notes: str = ""             # anything else a user needs to know about this table
    extra: dict = field(default_factory=dict, compare=False, hash=False)

    @property
    def table_id(self) -> str:
        """Stable identifier, for example ``2018_240_transactions``."""
        return f"{self.year}_{self.level}_{self.kind}"


def _specs() -> list[TableSpec]:
    """Return every table specification. Kept as a function so the list reads top to bottom by year."""
    S: list[TableSpec] = []
    add = S.append

    # ------------------------------------------------------------------ 1990
    # 177 commodities. The sheets carry codes but no names; names are in 177-DESC.xls.
    # The final demand and total output columns are empty in all four files (see the
    # issue register), so these tables can be read but not balanced.
    common90 = dict(year=1990, level=177, sheet=0, code_row=3, name_row=None, row_code_col=1,
                    row_label_col=None, first_row=6, first_col=3, n_sector_rows=177, n_sector_cols=177,
                    unit="In P1,000", to_million=0.001, stated_basis="at current Producers' Prices")
    add(TableSpec(kind="transactions", path="1990/COMP-USE.xls", row_axis="commodity", col_axis="commodity",
                  flows="total", notes="Commodity x commodity use matrix (competitive).", **common90))
    add(TableSpec(kind="transactions_domestic", path="1990/DOM-USE.xls", row_axis="commodity", col_axis="commodity",
                  flows="domestic", notes="Commodity x commodity use matrix (domestic).", **common90))
    add(TableSpec(kind="imports_matrix", path="1990/IMPORTS.xls", row_axis="commodity", col_axis="commodity",
                  flows="imports", notes="Import matrix. The sheet also holds Lotus macro text, kept as residue.", **common90))
    add(TableSpec(kind="make", path="1990/MAKE_0.xls", row_axis="industry", col_axis="commodity",
                  flows="make", notes="Make matrix. The diagonal is empty and the totals look rescaled (see issues).", **common90))

    # ------------------------------------------------------------------ 1994
    # 229, 59 and 11 commodities. "Version 2" tables use the industry technology assumption.
    def add94(level, folder, fn, kind, ra, ca, flows, unit, notes=""):
        add(TableSpec(year=1994, level=level, kind=kind, path=f"1994/{folder}/{fn}", sheet=0,
                      row_axis=ra, col_axis=ca, code_row=3, name_row=None, row_code_col=1, row_label_col=3,
                      first_row=6, first_col=5, n_sector_rows=level, n_sector_cols=level,
                      unit=unit, to_million=(0.001 if flows not in ("ratio",) else None), flows=flows,
                      stated_basis="at current producers' prices" if flows != "ratio" else "",
                      # The titles of the commodity x commodity tables say "Version 2: using the
                      # Industry Technology Assumption"; the make and commodity x industry tables
                      # are the inputs of that transformation and state no method.
                      stated_method=("industry technology assumption (Version 2)"
                                     if kind in ("transactions", "transactions_domestic", "imports_matrix",
                                                 "coefficients", "inverse") else ""),
                      notes=notes))

    thousand = "In thousand pesos"
    for level, folder, files in [
        (229, "229", [("USE-2_0.xls", "transactions", "commodity", "commodity", "total", "Commodity x commodity use matrix (competitive)."),
                      ("domestic_0.xls", "transactions_domestic", "commodity", "commodity", "domestic", ""),
                      ("import matrix_0.xls", "imports_matrix", "commodity", "commodity", "imports", ""),
                      ("TC-2_0.xls", "coefficients", "commodity", "commodity", "ratio", ""),
                      ("INV-2_0.xls", "inverse", "commodity", "commodity", "ratio", "Also holds output multipliers, linkage indices and ranks.")]),
        (59, "59", [("USE-2.xls", "transactions", "commodity", "commodity", "total", "Commodity x commodity use matrix (competitive)."),
                    ("USE.xls", "use_commodity_by_industry", "commodity", "industry", "use", "Commodity x industry use matrix (competitive)."),
                    ("MAKE.xls", "make", "industry", "commodity", "make", "Industry x commodity make matrix."),
                    ("domestic.xls", "transactions_domestic", "commodity", "commodity", "domestic", ""),
                    ("import matrix.xls", "imports_matrix", "commodity", "commodity", "imports", ""),
                    ("TC-2.xls", "coefficients", "commodity", "commodity", "ratio", ""),
                    ("TC.xls", "coefficients_commodity_by_industry", "commodity", "industry", "ratio", ""),
                    ("INV-2.xls", "inverse", "commodity", "commodity", "ratio", "Also holds linkage indices and ranks.")]),
        (11, "11", [("11x11USE-2.xls", "transactions", "commodity", "commodity", "total", "Commodity x commodity use matrix (competitive)."),
                    ("11x11domestic.xls", "transactions_domestic", "commodity", "commodity", "domestic", "Holds a duplicated total input row, kept as residue."),
                    ("11x11import_matrix.xls", "imports_matrix", "commodity", "commodity", "imports", ""),
                    ("11x11TC-2.xls", "coefficients", "commodity", "commodity", "ratio", ""),
                    ("11x11INV-2.xls", "inverse", "commodity", "commodity", "ratio", "Also holds linkage indices and ranks.")]),
    ]:
        for fn, kind, ra, ca, flows, notes in files:
            add94(level, folder, fn, kind, ra, ca, flows, thousand if flows != "ratio" else "ratio", notes)

    # ------------------------------------------------------------------ 2000
    # 240, 60 and 11 sectors. One header row: codes for sectors, short codes for the rest.
    def add00(level, fn, kind, code_row, first_row, notes=""):
        ratio = kind in ("coefficients", "inverse")
        add(TableSpec(year=2000, level=level, kind=kind, path=f"2000/{fn}", sheet=0,
                      row_axis="not stated", col_axis="not stated", code_row=code_row, name_row=code_row,
                      row_code_col=0, row_label_col=1, first_row=first_row, first_col=2,
                      n_sector_rows=level, n_sector_cols=level,
                      unit="ratio" if ratio else "In Thousand Pesos", to_million=None if ratio else 0.001,
                      flows="ratio" if ratio else "total", notes=notes))

    add00(240, "240-Sector Transaction Table , 2000.xlsx", "transactions", 3, 4)
    add00(240, "240-Sector Technical Coefficient Matrix, 2000.xlsx", "coefficients", 2, 3)
    add00(240, "240-Sector Inverse Matrix, 2000.xlsx", "inverse", 2, 3)
    add00(60, "60-Sector Transaction Table , 2000.xlsx", "transactions", 3, 4,
          "Six private-services rows do not match the 2000 classification file (see issues).")
    add00(60, "60-Sector Technical Coefficient Matrix, 2000_0.xlsx", "coefficients", 3, 4)
    add00(60, "60-Sector Inverse Matrix, 2000_0.xlsx", "inverse", 3, 4)
    add00(11, "11 sector Transaction Table, 2000_0.xlsx", "transactions", 4, 5)
    add00(11, "11 sector technical coefficient, 2000_0.xlsx", "coefficients", 3, 4)
    add00(11, "11 scetor inverse, 2000_0.xlsx", "inverse", 3, 4, "Also holds backward and forward linkage rankings.")

    # ------------------------------------------------------------------ 2006
    # 240 sectors; code row and name row. NSCB_2006 IO - 240 sector (2).xlsx holds the same
    # three tables cell for cell and is not interpreted a second time.
    for fn, kind in [("240-Transaction Table.xlsx", "transactions"),
                     ("240-Transaction coefficient.xlsx", "coefficients"),
                     ("240-Leontief Inverse.xlsx", "inverse")]:
        ratio = kind != "transactions"
        add(TableSpec(year=2006, level=240, kind=kind, path=f"2006/{fn}", sheet=0,
                      row_axis="not stated", col_axis="not stated", code_row=3, name_row=4,
                      row_code_col=0, row_label_col=1, first_row=5, first_col=2,
                      n_sector_rows=240, n_sector_cols=240,
                      unit="ratio" if ratio else "in million pesos", to_million=None if ratio else 1.0,
                      flows="ratio" if ratio else "total"))

    # ------------------------------------------------------------------ 2012
    # 65 sectors. No inverse file was published with the tables we have.
    add(TableSpec(year=2012, level=65, kind="transactions", path="2012/2012 Input-Output Tables - Transaction Table.xlsx",
                  sheet=0, row_axis="not stated", col_axis="not stated", code_row=5, name_row=6, row_code_col=1,
                  row_label_col=2, first_row=7, first_col=3, n_sector_rows=65, n_sector_cols=65,
                  unit="in million pesos", to_million=1.0, stated_method="Industry Technology Assumption",
                  notes="Last column is labelled 'Total Use at Purchasers Price'; it equals total input for every sector."))
    add(TableSpec(year=2012, level=65, kind="coefficients", path="2012/2012 Input-Output Tables - Technical Coefficient.xlsx",
                  sheet=0, row_axis="not stated", col_axis="not stated", code_row=4, name_row=5, row_code_col=1,
                  row_label_col=2, first_row=6, first_col=3, n_sector_rows=65, n_sector_cols=65,
                  unit="ratio", to_million=None, flows="ratio", stated_method="Industry Technology Assumption"))

    # ------------------------------------------------------------------ 2018
    # 240, 80 and 16 industries. Rows carry product names ("Palay") and columns carry
    # activity names ("Growing of palay"), but the table equals the industry x industry
    # transformation of the 2018 supply and use tables (Eurostat model D), so both axes are
    # industries.
    for lev in (16, 80, 240):
        for fn, kind in [(f"{lev}-Industry Transaction Table, 2018.xlsx", "transactions"),
                         (f"{lev}-Industry Technical Coefficient Matrix, 2018.xlsx", "coefficients"),
                         (f"{lev}-Industry Inverse Matrix, 2018.xlsx", "inverse")]:
            ratio = kind != "transactions"
            add(TableSpec(year=2018, level=lev, kind=kind, path=f"2018/{fn}", sheet=0,
                          row_axis="industry", col_axis="industry", code_row=8, name_row=9,
                          row_code_col=0, row_label_col=1, first_row=10, first_col=2,
                          n_sector_rows=lev, n_sector_cols=lev,
                          unit="ratio" if ratio else "In million Philippine Pesos",
                          to_million=None if ratio else 1.0, flows="ratio" if ratio else "total",
                          stated_method="" if ratio else "equals model D (fixed product sales structure) applied to the 2018 supply and use tables"))
    sut = "2018/2018 Supply and Use Tables.xlsx"
    add(TableSpec(year=2018, level=240, kind="supply", path=sut, sheet="240_Supply", row_axis="product",
                  col_axis="industry", code_row=8, name_row=9, row_code_col=3, row_label_col=4, first_row=10,
                  first_col=5, n_sector_rows=240, n_sector_cols=240, unit="In million Philippine Pesos",
                  to_million=1.0, flows="supply", stated_basis="At Current Prices",
                  notes="'Total Supply at Purchasers' Prices' equals domestic production plus imports; there are no margin or tax columns. An unlabelled check column is kept as residue."))
    add(TableSpec(year=2018, level=240, kind="use", path=sut, sheet="240_Use", row_axis="product",
                  col_axis="industry", code_row=8, name_row=9, row_code_col=3, row_label_col=4, first_row=10,
                  first_col=5, n_sector_rows=240, n_sector_cols=240, unit="In million Philippine Pesos",
                  to_million=1.0, flows="use", stated_basis="At Current Prices"))
    return S


#: All table specifications, in the order of the source files.
SPECS: list[TableSpec] = _specs()

#: Lookup by table id.
SPEC_BY_ID: dict[str, TableSpec] = {s.table_id: s for s in SPECS}

#: Files that describe sectors rather than hold tables (read by ``registers.py``).
CLASSIFICATION_FILES = {
    "1990/177-DESC.xls": "Names of the 177 commodities of 1990.",
    "1994/229/IO-PSIC.xls": "1994 229-commodity list with its 1977 PSIC codes.",
    "1994/59/59-DESC.xls": "Names of the 59 commodities of 1994.",
    "2000/2000 IO Sector Classification Apr 26_0.xls": "2000 classification: 240 sectors grouped into 60 and 11.",
    "2018/2018 Input-Output Industry Classification_0.xlsx": "2018 classification: 240 industries grouped into 80 and 16.",
}

#: Files kept in the raw folder but not interpreted, with the reason.
NOT_INTERPRETED = {
    "2006/NSCB_2006 IO - 240 sector (2).xlsx": "Same three tables as the separate 2006 files, cell for cell.",
    "2012/2012 IO Tables December 7 2017.pdf": "One-page special release (scanned image); no table.",
    "2018/Press Release - 2018 IO.pdf": "Press release; no table.",
    "2018/Web Announcement_2018-IO_ONS -signed.pdf": "Release announcement; no table.",
}

#: The most detailed transactions table of each year. Time series start from these.
FINEST_LEVEL = {1990: 177, 1994: 229, 2000: 240, 2006: 240, 2012: 65, 2018: 240}
