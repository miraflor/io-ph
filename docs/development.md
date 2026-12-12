# Development

This page is for people who change io-ph: how the code is organised, how to add a new year or a new table, and how to test.

## Code layout

```text
src/io_ph/
  config.py           where the data and the concordance live (environment overrides)
  build/
    specs.py          layout specification of every published table; what each file states
    raw.py            file manifest, raw cells, merged-cell ranges
    parse.py          interpretation of one table: row items, column items, values, cell roles
    registers.py      table, item and sector registers; published classifications
    vocab.py          rules for the vocabulary of rows and columns that are not sectors
    issues.py         issue register (known problems in the published data)
    checks.py         checks run on the finished store through the public API
    pipeline.py       the build: runs all of the above and writes data/processed
  matrices.py         Table, coefficients, Leontief inverse, assembly of balanced tables, SUT and models A to D
  store.py            Database: registers, year tables, supply and use tables, concordance, series
  harmonize.py        Concordance, groups (strict and tolerant rules), combinations
  series.py           TimeSeries: harmonized tables, panels, export of a series
  export.py           CSV, JSON, Parquet and Excel writers
  cli.py              the io-ph command
  api.py              REST API (FastAPI)
  mcp_server.py       MCP server
tools/
  generate_docs.py        regenerates docs/data and the generated reference pages
  make_frontier_chart.py  draws docs/reports/img/frontier.png
tests/                    pytest suite (reads the built store)
```

Each module starts with a docstring that states the question it answers, a case where its approach works and one where it fails. Keep that convention when adding modules.

## Data flow

```text
data/raw/psa/*.xls(x)  --raw.py-->    raw_cells.parquet (every cell, with its role)
                       --parse.py-->  values, items --registers.py--> tables, sectors
concordance/vocabulary.csv ---------> vocabulary  (concept of every non-sector item)
concordance/units.csv --------------> concordance_units --harmonize.py--> combinations
store --checks.py--> checks.parquet;  issues.py --> issues.parquet
```

At query time: `Database` builds `Table` objects from `items` and `values`; `TimeSeries` sums the most detailed table of each year into the groups of the concordance.

## Adding a new year

When PSA publishes a new benchmark (for example 2024):

1. Put the files in `data/raw/psa/2024/` exactly as downloaded.
2. Add a `TableSpec` for every table in `src/io_ph/build/specs.py`: open the sheet, find the code row, the name row, the row code and label columns, the first data row and column, and the number of sectors. Record the unit and what the file states about price basis and method. Add the year to `FINEST_LEVEL`.
3. Run `io-ph build`. Check that the new tables have no unexpected `residue` (`io-ph raw --table 2024_..._transactions --role residue`) and that the identity check passes.
4. If the new tables use row or column labels the vocabulary does not cover, the build prints them; add rows to `concordance/vocabulary.csv`.
5. Add a `code_2024` and `name_2024` column to `concordance/units.csv`, placing every unit in its 2024 sector, splitting units where 2024 is more detailed. Add 2024 to `YEARS` and `FINEST` in `src/io_ph/harmonize.py`.
6. If the year has a published classification file, read it in `registers.py` (see how the 2000 and 2018 trees are read) so that within-year parents are available, and add an aggregation check in `checks.py`.
7. Run `io-ph build`, `pytest`, and `python tools/generate_docs.py`. Add any data problem you found to `src/io_ph/build/issues.py`.

## Testing

```bash
python -m pip install -e ".[build,test,api,mcp]"
io-ph build -q
pytest                 # about 50 tests, a few seconds once the store is built
```

The tests check, among other things: that a whole sheet can be rebuilt from the raw layer; that a second, independent reading of every source file (standard library XML for `.xlsx`, python-calamine for `.xls`) finds exactly the cells of the raw layer, with the same types and values; that total input equals total output in every balanced table; that computed coefficients and inverses equal the published ones; that model D reproduces 2018; that 2018 sums to its published 80-sector table; that every sector of a series is in exactly one group; that series preserve totals; that the CLI, the exports, the API and the MCP server answer. The API and MCP tests are skipped locally when their extras are not installed. CI installs and imports both server dependencies. Chart regeneration alone needs the `plot` extra; MkDocs is installed separately from `requirements-docs.txt`.

## Conventions

- Never edit a file in `data/raw/psa`. Corrections go in the concordance, the vocabulary or the issue register.
- A harmonized number never replaces a published one; derived tables carry `meta["source"]` and `meta["warnings"]`.
- Sum flows, then compute ratios; never sum coefficients or inverses.
- New checks that fail because of the data must name the issue that explains them (`EXPLAINED` in `checks.py`).


CI also compares the bundled and rebuilt numeric stores against the original archived Git commit (`IO_PH_BASELINE_SHA`). This compares all published numeric observations and representative harmonized transactions, coefficients, inverses, panels and SUT transformations under the explicit legacy zero policy. It tests numerical equivalence conditional on the existing concordance, not the validity of the concordance.
