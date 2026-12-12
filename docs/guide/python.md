# Python guide

Everything io-ph does is available from Python. The command line, the REST API and the MCP server are thin layers over the objects described here.

## Opening the store

```python
import io_ph
db = io_ph.open(missing="zero")                    # data/processed of the repository
db = io_ph.open("/path/to/processed")
db.summary()
```

`io_ph.open` returns a `Database` (`src/io_ph/store.py`). Parquet files are read on first use and kept in memory.

## Registers

```python
db.tables          # one row per published table (see docs/reference/data-model.md)
db.items           # every row and column item, with its standard concept
db.sectors         # every published sector list
db.vocabulary      # standard concepts of non-sector rows and columns
db.units           # the cross-year concordance
db.issues          # known data problems
db.checks          # checks run by the build
db.files           # source files with checksums
db.sector_list(2000, 60)             # one sector list, with parents
db.raw_cells(table_id="2018_240_supply", role="residue")
```

## Year tables

```python
db.transactions(2018)                    # most detailed level (240)
db.transactions(2018, level=16)
db.transactions(1994, flows="domestic")  # also "imports" (1990, 1994)
db.coefficients(2006)                    # computed from the transactions
db.coefficients(2006, source="published")
db.inverse(2006)                         # computed from the computed coefficients
db.inverse(2006, source="published")
db.table(1994, "make", 59)               # any published table by kind
db.table(table_id="2018_240_use")
```

A request for something that was not published raises `KeyError` with the list of what exists, for example `db.inverse(2012, source="published")`.

## The Table object

A `Table` (`src/io_ph/matrices.py`) keeps the layout PSA prints, with row and column dictionaries.

| Attribute or method | What it gives |
| --- | --- |
| `meta` | provenance: `table_id`, `year`, `level`, `kind`, `unit`, `to_million`, `source` (`published`, `computed`, `derived`, `harmonized`), `warnings` |
| `rows`, `cols` | item dictionaries: `key`, `position`, `code`, `label`, `role`, `concept`, `series_concept`, `item_role`, `sign` |
| `data` | all numbers, indexed by row key and column key; blank cells are NaN |
| `Z`, `F`, `W`, `corner` | sector by sector, sector rows by other columns, other rows by sector columns, other by other (missing policy selected when opening the store) |
| `x` | total output by sector |
| `col_by_concept("exports")`, `row_by_concept("compensation")` | one column or row by its standard concept |
| `sectors` | key, code and name of the sectors |
| `in_million()` | copy converted to million pesos |
| `to_wide()` | the table as printed, with `(key, label)` headers |
| `long()` | one record per non-blank cell, with full descriptions |

Keys are codes, or labels where the table prints no code (2018 final demand columns), made unique with `#position` when needed.

Functions on tables: `io_ph.coefficients(t)`, `io_ph.leontief(a)`, `io_ph.output_multipliers(l)`.

## Supply and use tables

```python
s = db.sut(2018)        # 240 products by 240 industries
s = db.sut(1994)        # the 59-sector make and commodity by industry use matrices
s.V, s.U, s.fd, s.imports, s.va      # make matrix, use, final demand, imports, value added
s.q, s.g                              # product output, industry output
s.product_balance()                   # supply minus use per product
s.to_io("D")                          # Eurostat models "A", "B", "C" or "D"
```

See [the transformation method](../methods/sut-to-io.md).

## Time series

```python
ts = db.series([1994, 2000, 2006, 2018], rule="tolerant")
ts.groups                 # one row per group, with its sectors in every year
ts.mapping                # every published sector and its group
ts.grouping.S(2006)       # aggregation matrix of a year (groups by sectors)
ts.transactions(2006)     # harmonized table, million pesos
ts.coefficients(2006)
ts.inverse(2006)
ts.sut(2018)              # supply and use tables summed into the groups
ts.panel("total_output")  # groups by years
ts.long("coefficients")   # every year, tidy format
ts.warnings()             # warnings of every year
ts.export("out/series", fmt="parquet")
```

The concordance alone: `db.concordance.groups([2006, 2018], "strict")`, `db.concordance.count([...])`, `db.concordance.combinations()`, `db.concordance.validate()`.

## Exporting

```python
from io_ph.export import write_table, write_frame, table_to_dict
write_table(db.transactions(2018), "tt.xlsx")            # csv, json, parquet, xlsx
write_table(db.transactions(2018), "tt.csv", layout="long")
write_frame(db.tables, "tables.csv")
```

Wide CSV files have two header rows and two index columns `(key, label)`; read them back with `pd.read_csv(path, header=[0, 1], index_col=[0, 1])`.

## Building from Python

Install the `build` extra first (`python -m pip install -e ".[build]"`). The `excel` extra alone is sufficient for XLSX exports.

```python
from io_ph.build import build
build()                                  # same as `io-ph build`
build(raw_root="other/raw", out_dir="other/processed", verbose=False)
```

## Missing values and explicit zero policy

`io_ph.open()` preserves blanks, dashes and Excel errors as NaN in numerical blocks.
`io_ph.open(missing="zero")` opts into treating published blanks and single dashes as structural zeros. This is an analytical assumption, not a claim that every PSA blank is zero. Errors and other nonnumeric text remain NaN, as do missing computed/derived cells. SUT and time-series aggregation refuse incomplete numerical inputs. The 1990 source limitations still apply. Harmonization still uses its existing component-mapping convention for categories not separately reported; the missing policy is not an imputation model for unreported economic concepts.

`t.data` is always the original numerical grid; `t.text` preserves text markers including single dashes at item crossings. Use `t.numeric(missing="zero")` for an explicit one-off view, or `t.to_wide(include_text=True)` to inspect printed markers. Long, JSON and the Excel text sheet preserve the markers; wide CSV remains numerical. Use `--layout long` for a CSV that distinguishes text from missing observations.

CLI: `io-ph --missing zero get 2018 inverse`. The same global option applies before `series`, `panel`, `serve-api` and `serve-mcp`. Python server factories accept `missing="zero"` explicitly.
