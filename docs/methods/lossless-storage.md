# How io-ph keeps every published cell

This page explains what "lossless" means in io-ph and how it is checked. Implemented in `src/io_ph/build/raw.py` (raw cells), `src/io_ph/build/parse.py` (interpretation and roles) and `src/io_ph/build/checks.py` (checks).

## The question

Interpreting a spreadsheet means deciding which cells are codes, names and numbers. How can we be sure that no cell is lost along the way, including the cells that fit no category?

## The answer: store first, interpret second

The build copies every non-empty cell of every sheet of every source spreadsheet into `raw_cells.parquet`, with its file, sheet, row and column, its type, and its value exactly as stored. Any sheet can be rebuilt from this table; a test rebuilds the 2018 16-sector sheet and compares it cell by cell with a fresh read of the file (`tests/test_store.py`).

Only then is each table interpreted, according to its layout specification in `src/io_ph/build/specs.py`. Every cell of an interpreted sheet receives a role:

| Role | Meaning | Count in the current store |
| --- | --- | --- |
| `value` | a number (or text) at a crossing of a row item and a column item | 1,033,243 |
| `row_item` | a row code or row name | 11,045 |
| `col_item` | a column code or column name | 8,245 |
| `title` | text above the table (title, unit, notes) | 102 |
| `corner` | header labels at the top left | 96 |
| `separator` | lines of dashes, equal signs or bars from the old Lotus files | 21,828 |
| `residue` | anything outside the table grid | 278 |

Cells of files that hold no table get the role `classification` (classification files) or `not_interpreted` (the duplicate 2006 workbook). The check `lossless:roles` confirms that no cell of an interpreted sheet is left without a role, and `lossless:values` that the values table holds exactly the cells with role `value`. The original bundled report used a count check; the revised build checks each source coordinate and numeric or normalized text value.

## Examples of residue

Residue is where a less careful reader would lose information. In the current files it includes:

- Lotus macro commands and notes in the 1990 import matrix (`/RVD7..FX183~D7~`, "To valuate all 'value' entries, press Alt +V"), which suggest how the 1990 values were lost;
- a stray value below the 1990 domestic use matrix;
- extra rows of zeros and index numbers in the 1994 11-sector files;
- stray numbers below the 2000 240-sector table and a stray zero below the 2006 table;
- an unlabelled check column after the 2018 supply table, with differences such as -0.00113.

All of them are in `raw_cells` with role `residue`, and the issue register describes them.

## What is not stored

The raw layer represents the cell values returned by the spreadsheet reader, not an archival reproduction of workbook internals. The original source binaries remain authoritative. Reader-level normalization (including missing-value tokens), formulas, comments, and hidden or formatting information require independent verification; formatting (fonts, colours, column widths) is not stored. Merged-cell ranges are stored in `merged_cells.parquet`, because in the 2018 classification file they carry meaning.

## Reading raw cells

```python
db.raw_cells(table_id="1990_177_imports_matrix", role="residue")
db.raw_cells(file="2018/2018 Supply and Use Tables.xlsx", sheet="240_Supply")
```

From the command line: `io-ph raw --table 2018_240_supply --role residue`.
