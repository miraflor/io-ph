# Data model of the parquet store

The build (`io-ph build`, implemented in `src/io_ph/build/pipeline.py`) writes one parquet file per table into `data/processed`. This page lists every file and every column. Row and column numbers that point into a spreadsheet are 1-based, as Excel shows them; positions of items inside a published table are also 1-based, in printed order.

The files fall into these groups:

- **Inputs as published:** `files`, `raw_cells`, `merged_cells`.
- **Interpretation of the published tables:** `tables`, `items`, `values`, `sectors`, `tree_2000`, `tree_2018`.
- **Mappings maintained by hand:** `vocabulary` (from `concordance/vocabulary.csv`), `concordance_units` (from `concordance/units.csv`).
- **Results of the build:** `combinations`, `checks`, `issues`.

## files

One row per source file in `data/raw/psa`. Built by `build/raw.py: file_manifest`.

| Column | Meaning |
| --- | --- |
| `file` | path relative to `data/raw/psa`, with forward slashes |
| `year` | benchmark year (first folder of the path) |
| `bytes`, `md5` | size and MD5 checksum, to confirm a file is the one PSA published |
| `format` | file extension |
| `use` | `table` (interpreted), `classification`, `kept, not interpreted` |
| `note` | table ids read from the file, or why it is not interpreted |

## raw_cells

Every non-empty cell of every sheet of every spreadsheet, exactly as stored. Built by `build/raw.py: raw_cells`; roles added by the pipeline from `build/parse.py`. Any sheet can be rebuilt from this table (tested in `tests/test_store.py`), and a second, independent reading verifies the visible cells with the limitations described in the [storage method](../methods/lossless-storage.md) (`tests/test_raw_fidelity.py`).

| Column | Meaning |
| --- | --- |
| `file`, `sheet_index`, `sheet_name` | where the cell is |
| `row`, `col` | 1-based coordinates |
| `value_type` | `number`, `text`, `error` (an Excel error value such as `#REF!`), `bool` or `date`; the current files hold only `number`, `text` and `error` |
| `number` | the stored number (64-bit float); 1 or 0 for `bool`, the Excel serial number for `date`; empty for `text` and `error` |
| `text` | the stored text, exactly as written (leading zeros included); the error value for `error` (`#REF!`), "True" or "False" for `bool`, the ISO date for `date`; empty for numbers |
| `table_id` | the interpreted table this sheet belongs to (empty if none) |
| `role` | how the cell was used: `value`, `row_item`, `col_item`, `title`, `corner`, `separator`, `residue`; or `classification`, `not_interpreted`, `sheet_not_interpreted` for sheets that are not tables |

`residue` marks cells outside the table grid (macro notes, check columns, stray numbers). They are kept and listed in the issue register.

## merged_cells

Merged-cell ranges (`file`, `sheet_name`, `first_row`, `first_col`, `last_row`, `last_col`). In the 2018 classification file the merged ranges show which 240 industries belong to each 80 and 16 group.

## tables

The table register: one row per published table. Built by `build/registers.py: table_register` from `build/specs.py`.

| Column | Meaning |
| --- | --- |
| `table_id` | `<year>_<level>_<kind>`, for example `2018_240_transactions` |
| `year`, `level` | benchmark year and number of sectors |
| `kind`, `kind_description` | see the list of kinds below |
| `file`, `sheet` | source file and sheet (index or name) |
| `row_axis`, `col_axis` | `commodity`, `industry`, `product` or `not stated` |
| `n_row_items`, `n_col_items` | rows and columns of the published table (sectors plus other items) |
| `n_sector_rows`, `n_sector_cols` | how many of them are sectors |
| `n_values`, `n_text_values` | numbers, and text found in number positions |
| `n_residue_cells` | cells outside the grid |
| `unit` | unit as written in the file |
| `to_million` | factor that converts the table to million pesos (empty for ratios) |
| `flows` | `total`, `domestic`, `imports`, `make`, `use`, `supply` or `ratio` |
| `stated_basis`, `stated_method` | price basis and method as written in the file, or as established by the checks |
| `title` | title text above the table |
| `notes` | anything else a user needs to know |

Kinds of table:

| Kind | Meaning | Years |
| --- | --- | --- |
| `transactions` | transaction table with total flows (imports included in the flows, imports column in final demand) | all |
| `transactions_domestic` | domestic flows only | 1990, 1994 |
| `imports_matrix` | imported use by product | 1990, 1994 |
| `make` | output of each industry by product | 1990, 1994 (59) |
| `use_commodity_by_industry` | products used by industries | 1994 (59) |
| `coefficients` | technical coefficients as published | 1994, 2000, 2006, 2012, 2018 |
| `coefficients_commodity_by_industry` | coefficients of the commodity by industry use matrix | 1994 (59) |
| `inverse` | Leontief inverse as published | 1994, 2000, 2006, 2018 |
| `supply`, `use` | supply and use tables | 2018 |

## items

Every row item and column item of every table. Built by `build/registers.py: item_register` and `attach_vocabulary`.

| Column | Meaning |
| --- | --- |
| `table_id`, `axis` | table and `row` or `col` |
| `position` | 1-based position in printed order |
| `code`, `label` | code and name as printed (cleaned of line breaks and surrounding spaces) |
| `role` | `sector` or `other` |
| `src_index` | spreadsheet row (for rows) or column (for columns) |
| `concept` | standard concept from the vocabulary (`sector` for sectors) |
| `series_concept` | coarse concept used by time series (empty for totals and indicators) |
| `item_role` | `sector`, `component`, `total`, `indicator` or `other` |
| `sign` | multiplier that turns the printed sign into the standard sign (imports become positive) |

## values

One row per non-empty cell at a crossing of a row item and a column item, except lines of separator characters (several dashes, equal signs or bars). Built by `build/parse.py`.

| Column | Meaning |
| --- | --- |
| `table_id`, `row_pos`, `col_pos` | table and item positions |
| `value` | the number (empty when the cell holds text) |
| `value_text` | text printed in a number position: a single dash (`-`), an Excel error value (`#VALUE!`) or a word |
| `src_row`, `src_col` | the raw cell it came from |

A blank cell has no row here. A single dash at a crossing is a row with `value_text` `-` and no number. Numeric blocks preserve missing observations unless the caller explicitly selects `missing="zero"`, which reads blanks and single dashes as 0 and never fills error or other text cells.

## sectors

Every sector of every published sector list. Built by `build/registers.py: sector_register`.

| Column | Meaning |
| --- | --- |
| `year`, `level`, `position`, `code` | the sector |
| `name`, `name_source` | name, and where it was read (the table, `177-DESC.xls` for 1990, `59-DESC.xls` for 1994 at 59) |
| `activity_name` | 2018 only: the column name ("Growing of palay") |
| `psic1977` | 1994 at 229 only: 1977 PSIC codes and descriptions, joined by `;` |
| `parent_11`, `parent_60` | 2000: codes of the published 11 and 60 groups |
| `parent_16`, `parent_80` | 2018: codes of the published 16 and 80 groups |

`tree_2000` and `tree_2018` hold the published classifications as read, one row per finest sector, with the codes and descriptions of every level.

## vocabulary

Copy of `concordance/vocabulary.csv`: one row per native non-sector item per year and kind. Columns `year`, `kind`, `axis`, `code`, `label`, `concept`, `series_concept`, `item_role`, `sign`, `note`. The full listing is in [`vocabulary.md`](vocabulary.md); the rules that produced the first version are in `src/io_ph/build/vocab.py`.

## concordance_units

Copy of `concordance/units.csv`: one row per content unit.

| Column | Meaning |
| --- | --- |
| `unit_id`, `unit_label` | identifier and description of the content |
| `minor` | `yes` for small activities that the tolerant rule leaves in their old sector |
| `notes` | why a placement was chosen when it is an assumption |
| `code_<year>`, `name_<year>` | the sector that holds the unit in each year (most detailed list) |
| `code_2018_80`, `code_2018_16` and names | published 2018 parents of the unit's 2018 sector |

## combinations

For every combination of two or more years: `combination`, `n_years`, `span_years`, `includes_2012`, `includes_1990`, `groups_strict`, `groups_tolerant`. Recomputed by every build from the concordance.

## checks

One row per check: `check_id`, `description`, `subject`, `value`, `threshold`, `passed`, `explained_by_issue`, `note`. See [`docs/data/checks.md`](../data/checks.md).

## issues

One row per known data problem: `issue_id`, `year` (0 for all years), `table_id` (one or more ids separated by `;`, empty for a whole year), `severity`, `title`, `description`, `evidence`, `handling`. See [`docs/data/issues.md`](../data/issues.md).
