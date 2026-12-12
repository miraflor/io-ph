# io-ph

[![Data and package validation](https://github.com/miraflor/io-ph/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/miraflor/io-ph/actions/workflows/ci.yml)

**Research preview (v0.1.0).** Historical concordance and cross-year accounting comparability are still under review.

Philippine input-output and supply-use tables from the Philippine Statistics Authority (PSA), in one standardized, source-preserving store, with tools to read any year and to stitch time series across years.

- **Original source files are retained.** The shipped raw layer contains 1,260,653 non-empty cells read from the source spreadsheets, each with the type the file stores (number, text or Excel error value), and every cell of an interpreted sheet has a recorded role (value, label, title, residue). See [cell preservation](docs/methods/lossless-storage.md).
- **Any year, any table.** Transaction tables, domestic and import matrices, make and use matrices, technical coefficients and Leontief inverses (as published, or computed), and the 2018 supply and use tables with the Eurostat transformations to a symmetric table (models A to D).
- **Time series from a concordance.** A cross-year concordance of 310 content units gives, for any combination of benchmark years, the finest common groups implied by the draft concordance under the strict rule; io-ph then produces harmonized transaction tables, coefficients, inverses and panels for every year of the series.
- **Several ways in.** Python package, command line (`io-ph`), REST API and MCP server; exports to CSV, JSON, Parquet and Excel.
- **Documented problems.** Known issues in the published data are registered, copied into the warnings of the tables they concern, and tied to the checks that found them.

## Coverage

| Year | Published sector lists | Tables in the store | Unit |
| --- | --- | --- | --- |
| 1990 | 177 | transactions (total, domestic), imports, make; values largely missing | thousand pesos |
| 1994 | 229, 59, 11 | transactions (total, domestic), imports, coefficients, inverse; make and commodity by industry use at 59 | thousand pesos |
| 2000 | 240, 60, 11 | transactions, coefficients, inverse | thousand pesos |
| 2006 | 240 | transactions, coefficients, inverse | million pesos |
| 2012 | 65 | transactions, coefficients | million pesos |
| 2018 | 240, 80, 16 | transactions, coefficients, inverse; supply and use tables at 240 | million pesos |

47 published tables, 1,033,245 values. The list of source files with checksums is in [`docs/data/sources.md`](docs/data/sources.md).

## Quick start

```bash
git clone https://github.com/miraflor/io-ph.git io-ph && cd io-ph
python -m pip install -e .   # core only; use the bundled Parquet store
io-ph info
```

Optional: `python -m pip install -e ".[excel]"` for XLSX exports, or `python -m pip install -e ".[build]"` before running `io-ph build`. REST, MCP, tests and plotting are separate extras.

```bash
io-ph get 2018 transactions -o tt2018.csv                  # published table
io-ph --missing zero get 2018 inverse -o l2018.csv                        # computed Leontief inverse
io-ph --missing zero get 2006 inverse --source published -o l2006.csv     # as PSA printed it
io-ph --missing zero get 2018 sut-io --model D -o d2018.csv               # supply and use -> industry by industry
io-ph frontier                                             # what each series length allows
io-ph --missing zero series 1994,2000,2006,2018 --rule tolerant -o out/series
```

Excel output needs the `excel` extra (or the `build` extra) installed first: `io-ph get 2018 transactions -o tt2018.xlsx`.

```python
import io_ph
db = io_ph.open(missing="zero")
t = db.transactions(2018)                 # Table: t.Z, t.F, t.W, t.x, t.meta["warnings"]
l = db.inverse(2006)                      # computed from the 2006 transaction table
d = db.sut(2018).to_io("D")               # reproduces PSA's intermediate block to numerical precision
ts = db.series([1994, 2000, 2006, 2018], rule="tolerant")
ts.transactions(2006)                     # 2006 summed into the series groups, million pesos
ts.panel("value_added_total")             # groups by years
```

More in [getting started](docs/guide/getting-started.md).

## How long a time series can be

The sector lists change between years. Under the strict rule, the finest common grouping is exact relative to the draft content-unit assignments; the tolerant rule deliberately ignores selected overlaps of unquantified economic size. io-ph computes these groups for all 57 combinations of years.

| Series | Consistent sectors (strict / tolerant) |
| --- | --- |
| 1994, 2000, 2006, 2018 | 166 / 177 |
| 1990, 1994, 2000, 2006, 2018 | 133 / 142 |
| 1994, 2000, 2006, 2012, 2018 | 42 / 53 |
| all six benchmark years | 38 / 49 |

2012, with only 65 sectors, limits every series that includes it; 1990's values are largely missing. Details and reasons are in [report 03](docs/reports/03-time-series-frontier.md); the method is in [harmonization](docs/methods/harmonization.md).

## Before you use the numbers

Run `io-ph issues --full`. The most important issues:

- **1990**: total output, total input and most final demand values are missing in the published files; coefficients cannot be computed.
- **2018**: some 240-level values look implausible next to 2006 (for example bakery products 1.85 trillion pesos, malt liquors 2.0 billion pesos); the 2018 supply table holds the same values.
- **2018 axes**: the rows carry product names but the table is industry by industry; it equals model D applied to the 2018 supply and use tables.
- **2000**: the 60-sector table conflicts with the 2000 classification file in six private-services groups.
- **The concordance is a draft** built from sector names; placements that are assumptions are marked in `concordance/units.csv`.

The bundled build report records 43 passes and three documented exceptions across 46 checks (`io-ph checks --failed`). A new build stops on unexplained failures and stages results before replacing the processed store. GitHub Actions tests both the bundled and rebuilt data. The bundled store includes the independent-reader fidelity correction. Issue prose is updated on access for compatibility until the next rebuild; CI verifies the rebuilt data.

**Cross-year caution:** monetary values are nominal, not inflation-adjusted. Some historical tables are commodity-by-commodity, 2018 is industry-by-industry, and the basis of some intervening tables is not stated. Sector-name harmonization alone does not make their accounting concepts identical. Use benchmark-year comparisons rather than treating these as a continuous annual series.

## Repository layout

```text
data/raw/psa/        PSA source files, as published (never edited)
data/processed/      parquet store written by `io-ph build`
concordance/         units.csv (cross-year concordance) and vocabulary.csv: the files you edit
src/io_ph/           the package (build, store, matrices, harmonize, series, export, cli, api, mcp_server)
docs/                guides, methods, reports, generated data pages, reference
examples/            short scripts
tests/               pytest suite
tools/               documentation and chart generators
```

## Documentation

Start at [`docs/README.md`](docs/README.md). Build the documentation locally with `python -m pip install -r requirements-docs.txt` followed by `python -m mkdocs serve`. The reports in [`docs/reports`](docs/reports) record what the PSA data contain and allow.

## Data source and licence

The tables are published by the Philippine Statistics Authority (and, for 1990 to 2000, by the agencies before it: the National Statistical Coordination Board and the National Statistics Office). Cite PSA as the source of the data. Check PSA's terms of use before redistributing the files in `data/raw/psa`.

This repository is publicly accessible, but no public licence for io-ph code or documentation has been selected. See [NOTICE.md](NOTICE.md). Public access does not establish permission to redistribute the original or derived data.

### Numerical missing-value policy

The default Python and CLI numerical policy preserves missing values. The analytical examples above explicitly use `missing="zero"` (CLI `--missing zero`) for the published blank/dash convention. Excel errors and other text are not zero-filled. See [the Python guide](docs/guide/python.md#missing-values-and-explicit-zero-policy).
