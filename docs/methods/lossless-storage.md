# How io-ph keeps every published cell

This page explains what "lossless" means in io-ph and how it is checked. Implemented in `src/io_ph/build/raw.py` (raw cells), `src/io_ph/build/parse.py` (interpretation and roles) and `src/io_ph/build/checks.py` (checks).

## The question

Interpreting a spreadsheet means deciding which cells are codes, names and numbers. How can we be sure that no cell is lost along the way, including the cells that fit no category?

## The answer: store first, interpret second

The build copies every non-empty cell of every sheet of every source spreadsheet into `raw_cells.parquet`, with its file, sheet, row and column, its type, and its value exactly as stored. Any sheet can be rebuilt from this table; a test rebuilds the 2018 16-sector sheet and compares it cell by cell with a fresh read of the file (`tests/test_store.py`).

The cells are read with openpyxl (`.xlsx`) and xlrd (`.xls`), which report the type that each cell has in the file: `number`, `text` or `error` (an Excel error value such as `#REF!`). A code printed as the text "001" stays the text "001", and an error value is kept as an error cell with its text. Earlier builds read the files through pandas, which decides one type for each column of a sheet: it stored 1,175 text codes as numbers ("001" became 1.0) and dropped 10 cells that held error values. The follow-up section of the [integrity review](../reports/04-integrity-review.md) describes how this was found and corrected.

A test reads every file a second time, with readers that share no code with the build (the Python standard library for `.xlsx`, python-calamine for `.xls`), and compares visible non-empty cells with the raw layer: unique coordinates, type and value (`tests/test_raw_fidelity.py`).

Only then is each table interpreted, according to its layout specification in `src/io_ph/build/specs.py`. The interpretation reads the cells of the raw layer, not the file again, so a value can only be a stored cell. Every cell of an interpreted sheet receives a role:

| Role | Meaning | Count in the current store |
| --- | --- | --- |
| `value` | a number, or text such as a single dash or an Excel error value, at a crossing of a row item and a column item | 1,033,249 |
| `row_item` | a row code or row name | 11,045 |
| `col_item` | a column code or column name | 8,245 |
| `title` | text above the table (title, unit, notes) | 102 |
| `corner` | header labels at the top left | 96 |
| `separator` | lines of dashes, equal signs or bars from the old Lotus files | 21,824 |
| `residue` | anything outside the table grid | 286 |

Cells of files that hold no table get the role `classification` (classification files) or `not_interpreted` (the duplicate 2006 workbook). The check `lossless:roles` confirms that no cell of an interpreted sheet is left without a role, and `lossless:values` that the values table holds exactly the cells with role `value`. The original bundled report used a count check; the revised build checks each source coordinate and numeric or normalized text value.

## Examples of residue

Residue is where a less careful reader would lose information. In the current files it includes:

- Lotus macro commands and notes in the 1990 import matrix (`/RVD7..FX183~D7~`, "To valuate all 'value' entries, press Alt +V"), which suggest how the 1990 values were lost;
- a stray value below the 1990 domestic use matrix;
- extra rows of zeros and index numbers in the 1994 11-sector files;
- stray numbers and Excel error values (`#REF!`) below the 2000 240-sector table, and a stray zero below the 2006 table;
- an unlabelled check column after the 2018 supply table, with differences such as -0.00113.

All of them are in `raw_cells` with role `residue`, and the issue register describes them.

## What is not stored

The raw layer holds the value and type of every non-empty cell, not every part of a workbook. The original source files remain authoritative. Not stored:

- formulas. The `.xlsx` files have none. Several `.xls` files have formulas, mainly totals (the 1990 domestic use, import and make files and most 1994 files); the file stores each formula together with its result, and the raw layer keeps that result;
- cell comments. The `.xlsx` files have none; the 1994 11-sector coefficient file (`1994/11/11x11TC-2.xls`) has two, both reading "Formula failed to convert" (cells D72 and D73);
- formatting (fonts, colours, column widths, number formats).

No source file has hidden rows, hidden columns or hidden sheets. Merged-cell ranges are stored in `merged_cells.parquet`, because in the 2018 classification file they carry meaning.

## Reading raw cells

```python
db.raw_cells(table_id="1990_177_imports_matrix", role="residue")
db.raw_cells(file="2018/2018 Supply and Use Tables.xlsx", sheet="240_Supply")
```

From the command line: `io-ph raw --table 2018_240_supply --role residue`.

The independent audit has a limitation: calamine cannot distinguish an XLS error cell from an empty cell. The current XLS corpus has no such errors according to the primary reader; if a future raw layer contains one, the audit fails pending better independent coverage. Dates are compared as serial numbers or exact ISO text where available; the current corpus has no dates. Original files, not Parquet, remain authoritative for formulas, comments and formatting.
