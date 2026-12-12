# io-ph documentation

## Guides

- [Getting started](guide/getting-started.md): install, build, first tables, first series.
- [Python guide](guide/python.md): `Database`, `Table`, `SUT`, `TimeSeries`, exports.
- [Command line guide](guide/cli.md): commands by task.
- [Stitching a time series](guide/time-series.md): choosing years and rules, reading the output.
- [REST API](guide/rest-api.md) and [MCP server](guide/mcp.md).
- [Editing the concordance and the vocabulary](guide/editing-the-concordance.md).

## Methods

- [How io-ph keeps every published cell](methods/lossless-storage.md).
- [Transaction tables, technical coefficients and the Leontief inverse](methods/io-arithmetic.md).
- [From supply and use tables to an input-output table](methods/sut-to-io.md): Eurostat models A to D, and what PSA did.
- [Harmonizing sectors across years](methods/harmonization.md): content units, groups, strict and tolerant rules.

## Reports

- [Philippine input-output and supply-use tables: data fields by table](reports/01-data-fields-online.md): every table found online, PSA and multi-country, with its fields (written before the PSA files were in hand).
- [What the PSA files contain, and how io-ph stores them without losing information](reports/02-psa-files-assessment.md).
- [How long and how detailed a time series the PSA files allow](reports/03-time-series-frontier.md).

- [Integrity review and conservative hardening](reports/04-integrity-review.md).

## Data pages (generated from the store)

- [Source files](data/sources.md), with checksums.
- [Published tables](data/tables.md).
- [Known data issues](data/issues.md).
- [Checks run by the build](data/checks.md).
- [Consistent sectors for every combination of years](data/combinations.md).

## Reference

- [Data model of the parquet store](reference/data-model.md).
- [Command line reference](reference/cli.md) (generated).
- [Vocabulary of rows and columns that are not sectors](reference/vocabulary.md) (generated).
- [Development](development.md): code layout, adding a year, testing.
