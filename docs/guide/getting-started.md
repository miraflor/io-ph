# Getting started

This guide takes you from a fresh clone to your first tables and your first time series.

## Requirements

Python 3.10 or newer. The core needs only NumPy, pandas, PyArrow and Click. Use an existing compatible Python environment (including Conda base) if preferred. Spreadsheet processing, servers, tests and plotting are optional extras.

## Install

From the repository root:

```bash
python -m pip install -e .            # core and the io-ph command
python -m pip install -e '.[excel]'   # optional XLSX exports
python -m pip install -e '.[build]'   # optional raw spreadsheet rebuild
python -m pip install -e '.[api]'     # optional REST API
python -m pip install -e '.[mcp]'     # optional MCP server
python -m pip install -e '.[test]'    # optional test tools
python -m pip install -e '.[plot]'    # optional chart generation
```

The editable install (`-e`) matters: io-ph finds its data relative to the repository (`data/raw/psa`, `data/processed`, `concordance/`). To keep data elsewhere, set the environment variables `IO_PH_DATA` (folder with `raw/psa` and `processed`) and `IO_PH_CONCORDANCE` (folder with `units.csv` and `vocabulary.csv`); see `src/io_ph/config.py`.

## Build the store

```bash
python -m pip install -e ".[build]"
io-ph build
```

The build reads the PSA files in `data/raw/psa` and writes the parquet store to `data/processed` in about half a minute. It prints one line per step and ends with the checks:

```text
[  25.7s] 46 checks run; failed: 3 (3 explained by the issue register, 0 unexplained)
```

The bundled report records three documented exceptions (1990 totals missing, the 2000 60-sector conflict, and the 1994 transformation). Their cause and extent are not fully established; new unexplained failures stop the build. `io-ph checks --failed` and `io-ph issues --full` explain them. The repository already contains a built store, so this step is only needed after you change a raw file, the concordance or the vocabulary.

## First look

```bash
io-ph info                       # years, tables, cells, checks
io-ph tables --year 2018         # the published tables of 2018
io-ph sectors 2018 --search rice # find sectors by name
io-ph issues                     # known problems in the data
```

## First tables

Install the `excel` or `build` extra before exporting XLSX files.

```bash
io-ph get 2018 transactions -o tt2018.xlsx           # published, as printed
io-ph --missing zero get 2018 coefficients -o a2018.csv             # computed from the transactions
io-ph --missing zero get 2006 inverse --source published -o l2006.csv
io-ph --missing zero get 2018 sut-io --model D -o d2018.csv         # from the supply and use tables
io-ph get 2000 transactions --level 11 --million     # converted to million pesos
```

The same in Python:

```python
import io_ph
db = io_ph.open(missing="zero")
t = db.transactions(2018)            # a Table
t.Z                                  # intermediate block (sector by sector)
t.F                                  # final demand and totals, as printed
t.W                                  # value added and totals, as printed
t.x                                  # total output
a = db.coefficients(2018)            # computed
l = db.inverse(2018)                 # computed from a
t.meta["warnings"]                   # known issues of this table
```

## First time series

```bash
io-ph frontier                                   # what each series length allows
io-ph groups 1994,2000,2006,2018 --rule tolerant # the groups
io-ph --missing zero series 1994,2000,2006,2018 --rule tolerant -o out/series
io-ph --missing zero panel 1994,2000,2006,2018 total_output --rule tolerant
```

The `series` command writes one folder with the groups, the mapping from every published sector to its group, the transaction table, coefficients and inverse of every year, panels of the main measures, and a `series.json` description. See [the time series guide](time-series.md).

## Where to go next

- [Python guide](python.md): the `Database`, `Table`, `SUT` and `TimeSeries` objects.
- [Command line guide](cli.md) and the [full command reference](../reference/cli.md).
- [REST API](rest-api.md) and [MCP server](mcp.md).
- [Methods](../README.md#methods): what is computed and why.
- [Reports](../README.md#reports): what the PSA data contain and allow.
