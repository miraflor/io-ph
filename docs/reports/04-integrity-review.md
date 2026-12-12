# Integrity review and conservative hardening

12 December 2026

## Verification performed

- All 55 source files matched both their documented byte sizes and MD5 hashes. This checks the bundled copies against the local manifest, not against live PSA downloads.
- The 310 content units have unique IDs, and 18 are marked minor. The editable vocabulary has no duplicate native-item keys. All 57 documented combinations of benchmark years reproduced their strict and tolerant group counts from the editable CSV using sector positions derived from its codes. This is a structural check, not independent economic validation of the mappings.
- The eight XLSX transaction tables (2000, 2006, 2012 and 2018) were read directly using openpyxl with the existing layout and vocabulary mappings. All had complete output denominators and finite computed coefficient blocks under the revised arithmetic. The older XLS tables could not be independently read in this environment.
- The existing generated check report records 43 passes and three documented exceptions: 1990 incomplete totals, 1994 model B relative discrepancy (0.0343), and 2000 240-to-60 aggregation relative discrepancy (0.36). These are inherited results, not a fresh execution of the full checks.
- Eleven additional regression tests passed, and all Python source, tests, examples and tools compiled. The existing integration tests could not run because the environment lacks pyarrow, xlrd, python-calamine and MCP; package installation was unavailable. The first integration test failed at Parquet import. GitHub Actions has been added to test both the bundled store and a fresh build in supported Python environments. Its execution is not yet verified.

## Changes made

- Build in a staging directory; reject unregistered files, missing raw-cell roles, unreadable merge ranges, unmapped vocabulary items, invalid concordance and unexplained check failures. Preserve the old store on ordinary validation failures. `--no-checks` remains an explicit opt-out for exploratory builds.
- Check interpreted values against raw-layer coordinates and values instead of comparing counts alone. Reject duplicate interpreted coordinates and ambiguous vocabulary keys.
- Do not invent an output denominator from intermediate purchases, or replace computed missing coefficients with zeros. Refuse non-finite coefficients when computing an inverse. Retain incomplete historical tables for inspection, but mask incomplete-year panel values. Carry source axis and price-basis metadata and tolerant-group warnings.
- Propagate global issue warnings. Validate grouping requests and normalize repeated years.
- Serialize non-finite values as JSON null; preserve interpreted text cells in JSON, long-form exports and a separate Excel sheet. The wide numeric CSV layout remains numeric-only; use raw/long exports for text.
- Require pandas 2.2 or later (below 3 pending compatibility testing), because the implementation uses the calamine engine and new stack API. Fail tests when the required store is missing rather than skipping the entire suite.
- Clarify the claims about losslessness, harmonization, nominal monetary values and differences in accounting axes. Correct the report's maximum sector count for combinations including 2012 to 64.

## Remaining scientific and engineering work

1. Validate the concordance against original classification definitions, not just names. Add per-unit sources, evidence, confidence and reviewer decisions. The strict rule is exact conditional on those assignments; the economic magnitude of the tolerant rule's ignored links is unknown.
2. Separate commodity-by-commodity and industry-by-industry comparisons or develop an explicit bridge, with documented valuation and import-treatment conventions. Million pesos are not constant-price pesos. Do not infer real growth from nominal benchmark-year flows.
3. Investigate the 2018 food and electronics shifts using independent PSA sources. Do not silently repair source values. The 1994 transformation mismatch is not necessarily a PSA error; the 2000 discrepancy likewise requires examination of the published classification versus the table's aggregation.
4. Strengthen independent raw-cell preservation tests. The original workbook binaries are authoritative; pandas' default missing-token handling may normalize literal text and the current raw-cell layer is not a full workbook archive. An independent XLS/XLSX reader audit is needed before claiming every cell is faithfully captured. Add a SHA-256 manifest with source URLs, acquisition dates and version history. Use source-specific metadata for each workbook.
5. Add normalized checks for all accounting identities and output/input balances, spectral radius and numerical conditioning diagnostics, and regression limits for documented source exceptions. Compare rebuilt logical tables against the shipped store. Pin a reproducible dependency environment once the CI workflow passes.
6. CSV wide exports and some interface outputs remain less rich than JSON/long exports (e.g. table-level warnings may not travel with a standalone CSV). Add metadata sidecars or a standard export bundle if needed.
7. Before public distribution, settle the code licence, verify source redistribution rights, and require the CI checks in GitHub branch protection. The package is currently designed to run from a repository clone; a wheel installed outside a clone does not automatically include the external data and concordance.

No source data, processed Parquet files, or concordance assignments were modified. The generated documentation pages still describe the bundled store; regenerate them after the first successful fresh build. No licence was chosen and no external repository was changed.
