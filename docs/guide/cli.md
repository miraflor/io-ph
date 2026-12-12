# Command line guide

The `io-ph` command is installed with the package (`src/io_ph/cli.py`). This guide shows the commands by task; the complete options of every command are in the [command reference](../reference/cli.md), and `io-ph <command> --help` prints them too.

## Conventions

- Tables are printed as CSV on standard output unless `-o/--output` names a file.
- The format follows `-f/--format` (`csv`, `json`, `parquet`, `xlsx`) or the extension of the output file.
- `--layout wide` (default) writes the numeric grid; `--layout long` also preserves text markers.
- `--missing preserve` (default) keeps missing numerical values; `--missing zero` explicitly assumes published blanks and single dashes are zeros, never errors. Put the option before the subcommand.
- Warnings about known data problems are printed on standard error, so they do not mix with the data.
- `--store PATH` (or the variable `IO_PH_STORE`) points to another store.
- Years of a combination are written with commas: `1994,2000,2006,2018`.

## Building and inspecting

Install `python -m pip install -e ".[build]"` before rebuilding the store; install the `excel` extra for XLSX export if the build extra is absent.

| Task | Command |
| --- | --- |
| Build the store | `io-ph build` |
| Build quietly, without checks | `io-ph build -q --no-checks` |
| Summary of the store | `io-ph info` |
| Published tables | `io-ph tables`, `io-ph tables --year 1994 --kind make` |
| Sector list of a year | `io-ph sectors 2000 --level 60` |
| Find a sector | `io-ph sectors 2018 --search cement` |
| Checks and failures | `io-ph checks`, `io-ph checks --failed` |
| Known data problems | `io-ph issues`, `io-ph issues --year 1990 --full` |

## Getting one table of one year

```bash
io-ph get YEAR KIND [--level N] [--source computed|published] [--model A|B|C|D] [--million]
```

| KIND | Table |
| --- | --- |
| `transactions` | transaction table (total flows) |
| `domestic`, `imports` | domestic flows and import matrix (1990, 1994) |
| `coefficients` | technical coefficients, computed (default) or `--source published` |
| `inverse` | Leontief inverse, computed (default) or `--source published` |
| `make` | make matrix (1990 at 177, 1994 at 59) |
| `use-by-industry` | commodity by industry use matrix (1994 at 59) |
| `supply`, `use` | supply and use tables (2018) |
| `sut-io` | symmetric table from the supply and use tables, `--model D` by default (2018, 1994) |

Examples:

```bash
io-ph get 2018 transactions --level 80 -o tt2018_80.xlsx
io-ph --missing zero get 1994 coefficients --level 229 --source published -o tc1994.csv
io-ph --missing zero get 2012 inverse -f json -o l2012.json         # computed: 2012 published no inverse
io-ph --missing zero get 2018 sut-io --model A -o a2018.csv          # product by product, product technology
io-ph get 2000 transactions --level 11 --million --layout long
```

## Raw cells

```bash
io-ph raw --table 1990_177_imports_matrix --role residue
io-ph raw --file "2018/2018 Supply and Use Tables.xlsx" -o sut_raw.parquet
```

## Concordance and time series

| Task | Command |
| --- | --- |
| Counts for every combination | `io-ph combos`, `io-ph combos --without-2012 --min-years 4` |
| Best combination per series length | `io-ph frontier`, `io-ph frontier --rule tolerant` |
| Groups of a combination | `io-ph groups 1994,2000,2006,2018 --rule tolerant` |
| Sector-to-group mapping | `io-ph groups 1994,2000,2006,2018 --mapping -o map.csv` |
| Whole series in one folder | `io-ph --missing zero series 1994,2000,2006,2018 --rule tolerant -o out/series` |
| One year of a series | `io-ph --missing zero series-table 2006,2012,2018 2012 inverse -o l.csv` |
| One measure by group and year | `io-ph --missing zero panel 2006,2018 exports -o exports.csv` |
| Check the concordance | `io-ph concordance check` |
| Find units by name | `io-ph concordance find copra` |

## Servers

```bash
io-ph --missing zero serve-api --port 8000      # REST API, docs at http://127.0.0.1:8000/docs
io-ph --missing zero serve-mcp   # MCP server on standard input/output
```

See [REST API](rest-api.md) and [MCP server](mcp.md).
