# Integrity review and conservative hardening

12 December 2026

## Verification performed

- All 55 source files matched both their documented byte sizes and MD5 hashes. This checks the bundled copies against the local manifest, not against live PSA downloads.
- The 310 content units have unique IDs, and 18 are marked minor. The editable vocabulary has no duplicate native-item keys. All 57 documented combinations of benchmark years reproduced their strict and tolerant group counts from the editable CSV using sector positions derived from its codes. This is a structural check, not independent economic validation of the mappings.
- The eight XLSX transaction tables (2000, 2006, 2012 and 2018) were read directly using openpyxl with the existing layout and vocabulary mappings. All had complete output denominators and finite computed coefficient blocks under the revised arithmetic. The older XLS tables could not be independently read in this environment.
- The existing generated check report records 43 passes and three documented exceptions: 1990 incomplete totals, 1994 model B relative discrepancy (0.0343), and 2000 240-to-60 aggregation relative discrepancy (0.36). These are inherited results, not a fresh execution of the full checks.
- Eleven additional regression tests passed, and all Python source, tests, examples and tools compiled. The existing integration tests could not run because the environment lacks pyarrow, xlrd, python-calamine and MCP; package installation was unavailable. The first integration test failed at Parquet import. GitHub Actions has been added to test both the bundled store and a fresh build in supported Python environments. Its execution is not yet verified.

## Changes made

- Build in a staging directory; reject unregistered files, missing raw-cell roles, unreadable merge ranges, unmapped vocabulary items, invalid concordance and unexplained check failures. Preserve the old store on ordinary validation failures. `--no-checks` remains an explicit opt-out for exploratory builds.
- Check interpreted values against raw-layer coordinates and values instead of comparing counts alone. Reject duplicate interpreted coordinates and ambiguous vocabulary keys.
- Do not invent an output denominator from intermediate purchases, or replace computed missing coefficients with zeros. Refuse non-finite coefficients when computing an inverse. Retain incomplete historical tables for inspection, but mask incomplete-year panel values. Carry source axis and price-basis metadata and tolerant-group warnings.
- Propagate global issue warnings. Validate grouping requests and normalize repeated years.
- Serialize non-finite values as JSON null; preserve interpreted text cells in JSON, long-form exports and a separate Excel sheet. The wide numeric CSV layout remains numeric-only; use raw/long exports for text.
- Require pandas 2.2 or later (below 3 pending compatibility testing), because the implementation uses the calamine engine and new stack API. Fail tests when the required store is missing rather than skipping the entire suite.
- Clarify the claims about losslessness, harmonization, nominal monetary values and differences in accounting axes. Correct the report's maximum sector count for combinations including 2012 to 64.

## Remaining scientific and engineering work

1. Validate the concordance against original classification definitions, not just names. Add per-unit sources, evidence, confidence and reviewer decisions. The strict rule is exact conditional on those assignments; the economic magnitude of the tolerant rule's ignored links is unknown.
2. Separate commodity-by-commodity and industry-by-industry comparisons or develop an explicit bridge, with documented valuation and import-treatment conventions. Million pesos are not constant-price pesos. Do not infer real growth from nominal benchmark-year flows.
3. Investigate the 2018 food and electronics shifts using independent PSA sources. Do not silently repair source values. The 1994 transformation mismatch is not necessarily a PSA error; the 2000 discrepancy likewise requires examination of the published classification versus the table's aggregation.
4. Strengthen independent raw-cell preservation tests. The original workbook binaries are authoritative; pandas' default missing-token handling may normalize literal text and the current raw-cell layer is not a full workbook archive. An independent XLS/XLSX reader audit is needed before claiming every cell is faithfully captured. Add a SHA-256 manifest with source URLs, acquisition dates and version history. Use source-specific metadata for each workbook.
5. Add normalized checks for all accounting identities and output/input balances, spectral radius and numerical conditioning diagnostics, and regression limits for documented source exceptions. Compare rebuilt logical tables against the shipped store. Pin a reproducible dependency environment once the CI workflow passes.
6. CSV wide exports and some interface outputs remain less rich than JSON/long exports (e.g. table-level warnings may not travel with a standalone CSV). Add metadata sidecars or a standard export bundle if needed.
7. Before public distribution, settle the code licence, verify source redistribution rights, and require the CI checks in GitHub branch protection. The package is currently designed to run from a repository clone; a wheel installed outside a clone does not automatically include the external data and concordance.

No source data, processed Parquet files, or concordance assignments were modified. The generated documentation pages still describe the bundled store; regenerate them after the first successful fresh build. No licence was chosen and no external repository was changed.

## Follow-up: independent reading of every source cell

13 December 2026. This section records work done after the review above, on item 4 of the remaining work (independent raw-cell preservation tests).

**What was checked.** Every source spreadsheet was read again without pandas, `.xlsx` files with openpyxl and `.xls` files with xlrd, and every non-empty cell was compared with `raw_cells.parquet` by coordinates, type and value. The steps of the GitHub Actions workflow were also run locally on Python 3.10 and 3.12 (tests on the bundled store, a fresh build, tests on the rebuilt store, and the strict documentation build), and they passed.

**What was found.** Every number in the raw layer matched the files exactly. These cells did not match:

- 10 cells that hold Excel error values were missing: `#REF!` in 8 cells below the 2000 240-sector transaction table, and `#VALUE!` in 2 cells of the 2018 240-industry coefficient table. The `#VALUE!` cells are inside the table: column of industry 210 (Ownership of dwellings), rows "Compensation of employees" and "Taxes less subsidies on production and imports". The 2018 240-industry transaction table prints a dash in the same cells.
- 1,175 code cells that the files store as text were stored as numbers, without their leading zeros ("001" became 1.0): the column codes of the 2000 tables, the product codes 001 to 099 of the 2018 supply and use sheets, and the codes of `1994/59/59-DESC.xls`.

The cause was `pandas.read_excel`, which decides one type for each column of a sheet: a column that holds a text code above numbers becomes a column of numbers, and an error cell becomes a missing value. The existing checks could not see it, because they compared the output of pandas with the output of pandas.

The same reading showed that the caution about formulas and comments in item 4 applies to the `.xls` files. Several of them have formulas, mainly totals (the 1990 domestic use, import and make files and most 1994 files); the file stores each formula with its result, and the raw layer keeps the result. `1994/11/11x11TC-2.xls` has two cell comments, both reading "Formula failed to convert" (cells D72 and D73). The `.xlsx` files have no formulas and no comments, and no file has hidden rows, columns or sheets.

**What was changed.**

- The raw layer is read with openpyxl and xlrd, which report the type each cell has in the file. Error values are kept with the type `error` and their text. The interpretation and the classification readers read the same cells, with no type guessing and no missing-value conversion (`src/io_ph/build/raw.py`, `parse.py`, `registers.py`, `pipeline.py`).
- Codes now appear as printed. This changed 705 item codes: the 2000 column codes now read "001" like the 2000 row codes, and the 2018 supply and use product codes 001 to 099 now read "001" like every other 2018 table. The sector lists, the concordance, the vocabulary, every numeric value and every check result are unchanged.
- The two `#VALUE!` cells are now text values of the 2018 coefficient table. The subsequent numerical-policy correction keeps both cells missing in published blocks, even when blank/dash zero-filling is explicitly selected. Both sets of error cells are in the issue register (`2000-error-cells`, `2018-coefficient-errors`).
- `tests/test_raw_fidelity.py` repeats the comparison on every test run, with readers that share no code with the build: the Python standard library for `.xlsx` and python-calamine for `.xls`. Run on the earlier store, it reports the 10 missing cells and the 1,175 cells with another type.
- python-calamine moved from the `build` extra to the `test` extra, because only the tests use it now.

**What remains of item 4.** A SHA-256 manifest with source addresses, acquisition dates and version history. Formulas and comments are now documented, but they are not stored.
