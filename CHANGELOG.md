# Changelog

## Unreleased

### Source cell types (pull request #1)

- The raw cell layer is read with openpyxl (`.xlsx`) and xlrd (`.xls`) instead of pandas, so every cell keeps the type the file stores. 10 cells that hold Excel error values were missing and are now kept (`value_type` `error`); 1,175 text codes are kept as text ("001" instead of 1.0).
- Tables are interpreted from the raw cells, with no type guessing. Item codes appear as printed: the 2000 column codes and the 2018 supply and use product codes 001 to 099 keep their leading zeros. The two `#VALUE!` cells of the 2018 240-industry coefficient table are text values.
- New issues `2000-error-cells` and `2018-coefficient-errors`.
- New test `tests/test_raw_fidelity.py`: a second, independent reading of every source cell.
- python-calamine moved from the `build` extra to the `test` extra.
- The README quick start uses a CSV example that works with the core install.
- Documentation corrected: several `.xls` files contain formulas (their stored results are kept) and one contains two cell comments (not kept).

### Missing-value policy (pull request #1)

- Numerical blocks preserve missing values by default; `missing="zero"` is explicit and applies only to published blanks/single dashes. Excel errors and other text are never zero-filled.
- Single dashes at item crossings were reattached to query tables from raw coordinates (replaced by the build in the follow-up below). The independent audit checks that coordinates are unique, and it fails, instead of skipping the cell, if an `.xls` file ever holds an Excel error value, which its second reader cannot check.
- SUT and harmonization require finite inputs; regression tests compare the original and revised economic outputs under the explicit legacy policy.
- Notice reflects public visibility without asserting redistribution rights.

### Follow-up to pull request #1

- The build keeps a single dash (`-`) at an item crossing as a text value in `values.parquet`, with no number, so every reader of the store sees it; the reattachment at query time is removed. 4 cells change from `separator` to `value`: industry 210 (Ownership of dwellings), rows for compensation and for net taxes, in the 2018 240-industry transaction and use tables.
- The stored issue register matches `build/issues.py` again (rebuilt `issues.parquet`); the text replacement at read time is removed, and a test compares the stored register with the code.
- The independent cell test compares dates as moments in time, not as text, because its two readers write dates in different formats. The current files contain no dates.
- The error of the Leontief inverse names `missing="zero"` when the default policy is active, and the MCP server instructions state the policy the server was started with.
- Changelog sections ordered: unreleased changes first.

## 0.1.0 - Research preview

- Original PSA benchmark-year inputs and standardized Parquet store (1990-2018).
- Cross-year sector concordance with strict and tolerant grouping rules.
- Python, CLI, REST and MCP interfaces; exports and supply-use transformations.
- Staged rebuilds, fail-fast validation, missing-value preservation and issue warnings.
- Documentation, integrity review and CI for bundled and rebuilt data.

The original source files, processed store and draft concordance are preserved from the reviewed archive. Known issues and limitations remain in the issue register.
