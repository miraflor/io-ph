"""Issue register: known problems in the published data, found while building the store.

Each issue says what is wrong, how it was found, and what io-ph does about it. Issues are
copied into the ``warnings`` of every table they concern, so a user who loads a table sees
them. ``table_id`` may list several tables separated by ``;``; an empty ``table_id`` means
the issue concerns every table of its year.

Severity: ``high`` (values cannot be used as they are), ``medium`` (use with care, or a
mapping decision was needed), ``low`` (cosmetic, kept for completeness), ``info`` (a
difference in convention that io-ph handles).
"""
from __future__ import annotations

import pandas as pd

ISSUES = [
    dict(issue_id="1990-empty-columns", year=1990, table_id="", severity="high",
         title="1990 total output, total input and most final demand values are missing",
         description=("In the 1990 files the total output column and the total input row hold no values, although the sheet "
                      "title says that a blank cell means zero. Final demand columns are almost empty (in the competitive "
                      "table: personal consumption has 12 non-zero entries out of 177, government consumption none, capital "
                      "formation 2, changes in stocks 39, exports 26, imports 15). Value added rows are partial (non-zero "
                      "entries: compensation 6, depreciation 38, indirect taxes 31, operating surplus 1). Almost no large "
                      "values survive in the matrix. A Lotus macro note in the imports file (/RVD7..FX183, 'press Alt+V') "
                      "suggests the values were formulas whose results were lost when the files were converted."),
         evidence="Non-zero counts of the non-sector rows and columns of 1990_177_transactions.",
         handling="Kept exactly as published. Coefficients and inverses cannot be computed; time series that include 1990 carry warnings and refuse to compute 1990 coefficients."),
    dict(issue_id="1990-make-diagonal", year=1990, table_id="1990_177_make", severity="high",
         title="1990 make matrix has an empty diagonal and rescaled totals",
         description="The diagonal of the 1990 make matrix is empty and its TOTAL row and column hold values between 4.7 and 6.4, which do not match the flows.",
         evidence="Diagonal share of the make matrix is zero; 1994 has 0.975.",
         handling="Kept as published; not used for any derived table."),
    dict(issue_id="1990-macro-text", year=1990, table_id="1990_177_imports_matrix", severity="low",
         title="Lotus macro text in the 1990 import matrix",
         description="Cells outside the table hold Lotus macro commands and notes (for example 'To valuate all value entries, press Alt +V').",
         evidence="Raw cells with role 'residue'.", handling="Kept as residue in the raw cell layer."),
    dict(issue_id="1994-no-tree", year=1994, table_id="", severity="medium",
         title="No published link between the 229, 59 and 11 sector lists of 1994",
         description=("PSA published the 1994 tables at three levels but no table that says which of the 229 commodities form each "
                      "of the 59 or 11 groups. The blocks are not contiguous. The total of all flows is equal at all three levels "
                      "(3,335,627,952 thousand pesos), so a reconstruction can be checked by sums."),
         evidence="Search of the 1994 files; equality of grand totals.",
         handling="Each level is stored as published. Time series use the 229 list."),
    dict(issue_id="1994-residue-rows", year=1994, table_id="1994_11_transactions;1994_11_transactions_domestic", severity="low",
         title="Extra rows in the 1994 11-sector files",
         description="The 11-sector use matrix has extra rows of zeros and index numbers below the table; the domestic matrix repeats the total input row.",
         evidence="Raw cells with role 'residue' or row items with concept 'other'.", handling="Kept; not used in calculations."),
    dict(issue_id="1994-transformation", year=1994, table_id="1994_59_transactions", severity="info",
         title="1994 commodity table is close to, but not equal to, model B",
         description=("The 1994 59-sector commodity x commodity table states the industry technology assumption. Applying model B "
                      "(product x product, industry technology) to the 1994 make and use matrices gives the same grand total and "
                      "the closest result of the four Eurostat models, but cells differ by up to 3.4% of the largest cell "
                      "(model A 4.1%, model D 3.9%, model C 14.1%). PSA's exact procedure is not documented in the files."),
         evidence="Check 'model_B:1994' in the checks table.",
         handling="The published table is used as published; SUT.to_io lets users compare the models."),
    dict(issue_id="2000-60-conflict", year=2000, table_id="2000_60_transactions;2000_60_coefficients;2000_60_inverse", severity="medium",
         title="2000 60-sector table conflicts with the 2000 classification file",
         description=("Summing the 240-sector table with the published classification reproduces the 11-sector table exactly but "
                      "not the 60-sector table: six private-services groups (60-codes 55 to 60) do not match. For example the "
                      "published row 'Private personal services' carries exactly the total that the classification assigns to "
                      "hotels and restaurants. The classification file also lists those 240 codes out of order."),
         evidence="Check 'aggregation 2000 240 -> 60' in the checks table.",
         handling="Both are stored as published. Time series use the 240 list, so they are not affected."),
    dict(issue_id="2000-stray-cells", year=2000, table_id="2000_240_transactions", severity="low",
         title="Stray numbers below the 2000 240-sector table",
         description="A few numbers sit outside the table grid (row 253, columns 23 to 26).",
         evidence="Raw cells with role 'residue'.", handling="Kept as residue."),
    dict(issue_id="2000-error-cells", year=2000, table_id="2000_240_transactions", severity="low",
         title="Excel error values below the 2000 240-sector table",
         description=("Cells around the stray numbers hold the Excel error #REF!: row 252, column 213; row 254, columns 23 to "
                      "26, 213 and 214; row 255, column 214. They are outside the table grid."),
         evidence="Raw cells with value_type 'error'.", handling="Kept as residue, with the error text."),
    dict(issue_id="2006-stray-cell", year=2006, table_id="2006_240_transactions", severity="low",
         title="Stray zero below the 2006 table", description="One zero outside the grid (row 253, column 17).",
         evidence="Raw cell with role 'residue'.", handling="Kept as residue."),
    dict(issue_id="2006-duplicate-workbook", year=2006, table_id="", severity="info",
         title="2006 tables published twice",
         description="NSCB_2006 IO - 240 sector (2).xlsx holds the same three tables as the separate 2006 files, cell for cell.",
         evidence="Cell-by-cell comparison.", handling="The workbook is kept in the raw layer but not interpreted again."),
    dict(issue_id="2012-coarse", year=2012, table_id="", severity="medium",
         title="2012 has only 65 sectors and no classification file",
         description=("The 2012 tables have 65 sectors, merge public and private education and health, and come without a "
                      "classification file or an inverse. The PDF in the archive is a one-page release notice. Any time series "
                      "that includes 2012 has at most 65 groups."),
         evidence="Files in the archive.", handling="Stored as published; placements of 2012 sectors in the concordance are partly assumptions."),
    dict(issue_id="2018-implausible-values", year=2018,
         table_id="2018_240_transactions;2018_240_coefficients;2018_240_inverse;2018_240_supply;2018_240_use;2018_80_transactions;2018_80_coefficients;2018_80_inverse",
         severity="high", title="Some 2018 sector values look implausible",
         description=("Several 2018 240-level values are far from the 2006 values of the same sectors in the same source: bakery "
                      "products 1.85 trillion pesos (5.1% of all output, about twelve times its 2006 level), malt liquors 2.0 "
                      "billion (33.1 billion in 2006), cigarettes 5.4 billion (23.1 billion in 2006), coffee roasting 2.2 billion "
                      "(31.0 billion in 2006). The 2018 supply table holds the same values, so the cause is in the published "
                      "files. The 80-sector food and beverage groups inherit the effect."),
         evidence="Output shares by sector, 2006 against 2018; supply table rows and columns of the same sectors.",
         handling="Kept as published. Users should not read these sectors at face value; aggregate food, beverages and tobacco when comparing years."),
    dict(issue_id="2018-check-column", year=2018, table_id="2018_240_supply", severity="low",
         title="Unlabelled check column in the 2018 supply sheet",
         description="A column without a header after the table holds small differences (for example -0.00113).",
         evidence="Raw cells with role 'residue'.", handling="Kept as residue."),
    dict(issue_id="2018-coefficient-errors", year=2018, table_id="2018_240_coefficients", severity="low",
         title="Excel error values in the 2018 240-industry coefficient table",
         description=("In the column of industry 210 (Ownership of dwellings), the rows 'Compensation of employees' and 'Taxes "
                      "less subsidies on production and imports' hold the Excel error #VALUE! instead of a coefficient. The "
                      "2018 240-industry transaction table prints a dash ('-') in the same cells."),
         evidence="Raw cells with value_type 'error' (rows 252 and 254, column 212 of the coefficient sheet).",
         handling=("Kept as error text with no number; published blocks retain NaN even under the explicit zero policy. The computed coefficients depend on the separate transaction-table dash convention.")),
    dict(issue_id="2018-axes", year=2018, table_id="2018_240_transactions;2018_80_transactions;2018_16_transactions", severity="info",
         title="2018 rows carry product names but are industries",
         description=("The 2018 transaction tables label rows with product names ('Palay') and columns with activity names "
                      "('Growing of palay'). The table equals model D (fixed product sales structure) applied to the 2018 supply "
                      "and use tables, which gives an industry by industry table."),
         evidence="Check 'model D 2018' in the checks table (maximum difference 0).", handling="Recorded as industry x industry in the register."),
    dict(issue_id="2018-price-label", year=2018, table_id="2018_240_supply;2018_240_use", severity="info",
         title="'Purchasers' prices' label without margins or taxes",
         description="The supply sheet calls its total 'Total Supply at Purchasers' Prices', but the total equals domestic production plus imports; there are no trade margin, transport margin or tax columns.",
         evidence="Row sums of the supply sheet.", handling="Recorded in the register; no valuation layers can be derived."),
    dict(issue_id="units-differ", year=0, table_id="", severity="info",
         title="Units differ between years",
         description="1990 to 2000 are in thousand pesos; 2006 to 2018 in million pesos.",
         evidence="Table titles.", handling="Each table keeps its unit; time series convert everything to million pesos."),
    dict(issue_id="imports-sign", year=0, table_id="", severity="info",
         title="Imports are printed with different signs",
         description="1994 and 2000 print imports as negative entries; 2006, 2012 and 2018 print positive imports that are subtracted.",
         evidence="Column sums of the imports columns.", handling="The vocabulary stores a sign for each imports column; time series show imports as positive numbers."),
    dict(issue_id="electronics-break", year=0, table_id="", severity="medium",
         title="Break in the electronics series between 2006 and 2018",
         description="Semiconductors and other electronic components are 9.9% of total output in 2006 and 1.3% in 2018. The cause is not established.",
         evidence="Output shares of 2006 sector 150 and 2018 sector 133.", handling="None; flagged for users of time series."),
    dict(issue_id="concordance-draft", year=0, table_id="", severity="medium",
         title="The cross-year concordance is a draft",
         description="The concordance was built from sector names (and the 1977 PSIC codes for 1994). Placements marked in its notes column are assumptions.",
         evidence="concordance/units.csv, column 'notes'.", handling="Edit concordance/units.csv and rebuild; group counts and lists follow."),
]


def issue_register() -> pd.DataFrame:
    """The issues as a data frame (``year`` 0 means all years)."""
    return pd.DataFrame(ISSUES)
