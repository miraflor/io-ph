# What the PSA files contain, and how io-ph stores them without losing information

12 December 2026

This report answers a question asked when the PSA files were first obtained: can these files be cleaned and reformatted into normalized tables with standard collapsible codes across the time series, and if not, what is the best that can be done without losing any information? The figures below are produced by the build (`io-ph build`) and can be checked with `io-ph checks`, `io-ph issues` and the pages in [`docs/data`](../README.md#data-pages-generated-from-the-store).

## Short answer

Converting the files into normalized tables without losing information is possible, and io-ph does it. One set of codes that collapses the same way in every year is not in the files, and cleaning cannot produce it: it has to be built as a separate concordance layer above the published tables, and any level shared by all years is coarse. How coarse is the subject of [report 03](03-time-series-frontier.md).

## What the archives hold

The files came in the archives `IO_tables.zip` and `IO_data_new.zip`. `IO_tables.zip` contains everything in `IO_data_new.zip` except the 2018 supply and use tables, which only `IO_data_new.zip` has. The 2006 combined workbook (`NSCB_2006 IO - 240 sector (2).xlsx`) matches the separate 2006 files cell for cell, the 2012 files ending in `_1` are byte-identical copies, and the PDF files are one-page release notices with no classification. The repository keeps every distinct file once, in [`data/raw/psa`](https://github.com/miraflor/io-ph/tree/main/data/raw/psa); the list with checksums is in [`docs/data/sources.md`](../data/sources.md).

| Year | Published sector lists | Unit | Imports column | Collapse within the year |
| --- | --- | --- | --- | --- |
| 1990 | 177 | thousand pesos | almost empty | one list only |
| 1994 | 229, 59, 11 | thousand pesos | negative entries | no published link between the lists |
| 2000 | 240, 60, 11 | thousand pesos | negative entries | published; 240 to 11 exact, 240 to 60 conflicts |
| 2006 | 240 | million pesos | positive, subtracted | one list only |
| 2012 | 65 | million pesos | positive, subtracted | one list only; no classification file |
| 2018 | 240, 80, 16, and supply and use tables at 240 | million pesos | positive, subtracted | published; exact |

## What works

**Lossless storage.** The spreadsheets hold 1,260,653 non-empty cells, and the raw layer keeps every one of them exactly as stored, with the type the file gives it (number, text or Excel error value). The 47 interpreted sheets hold 1,074,847 of these cells, and every one of them received a role: 1,033,245 values, 11,045 row codes and names, 8,245 column codes and names, 102 title cells, 96 corner labels, 21,828 separator characters (the underline rows of the old Lotus files) and 286 residue cells that sit outside the table grids. The remaining cells belong to classification files (3,337) or to files kept but not interpreted again (182,469, mostly the duplicate 2006 workbook). No source file has hidden rows, columns or sheets. The `.xlsx` files have no formulas or comments. Several `.xls` files have formulas, mainly totals; the raw layer keeps the result that the file stores with each formula, not the formula. The 1994 11-sector coefficient file has two cell comments, which are not kept. Implemented in `src/io_ph/build/raw.py` and `src/io_ph/build/parse.py`; checked by `lossless:roles` and `lossless:values`, and by a second, independent reading of every file (`tests/test_raw_fidelity.py`). An earlier version of the store, read through pandas, held 1,260,643 cells: it missed 10 cells that hold Excel error values and stored 1,175 text codes as numbers (see the follow-up section of the [integrity review](04-integrity-review.md)).

**Coefficients and inverses add no information beyond the transaction tables.** For every year that publishes both, technical coefficients equal transactions divided by total input, and the published Leontief inverse equals the inverse computed here, with differences at the level of rounding (about 5e-9 for 1994 coefficients, 2e-8 for 1994 inverses, below 2e-8 for 2018). They are kept because they are part of the published record. Checked by the `coefficients:` and `inverse:` checks.

**1994 is internally consistent.** Total use equals domestic use plus imports exactly at the 229, 59 and 11 levels.

**The 2018 supply and use tables reproduce the 2018 transaction table exactly with Eurostat model D**, which assumes that a product is sold in the same pattern whichever industry makes it. Both the intermediate block and the final demand columns match (relative differences of about 2e-16). The product by product models do not match (model A gives thousands of negative cells). So the 2018 rows named "Palay" are industries, not products. See [`docs/methods/sut-to-io.md`](../methods/sut-to-io.md).

**Within-year collapse is exact for 2018** (240 to 80 to 16) **and for 2000 from 240 to 11**: summing the 240 table with the published classification gives the published coarser tables exactly.

## What does not work

**The same code means different sectors in different years.** The 2000, 2006 and 2018 lists all have 240 sectors, but not the same content or order: position 4 is Banana in 2000 and Sugarcane in 2006. Position by position, only 7 to 8 percent of names agree, and output shares by position correlate weakly (0.25 between 2000 and 2006, 0.09 between 2006 and 2018). Matched by name instead, 2006 and 2018 share 116 identical names out of 240, plus 12 nearly identical; 2000 and 2006 share 76, plus 24. Name matching misses sectors whose wording changed, and it cannot see a definition that changed under the same name.

**The published coarse groupings follow different principles.** In 2000, "Government services" is public administration plus public education plus public health, which is grouping by institution. In 2018, "Education" is public plus private education, which is grouping by activity. Neither nests inside the other. The most detailed lists of 1994, 2000, 2006 and 2018 keep public and private education and health apart, so both groupings can be rebuilt for those years.

**2012 sets the limit.** It has 65 sectors, one education sector, one health and social work sector, and no classification file. Any common level that includes 2012 has at most 65 groups and can only follow the grouping by activity.

**The 2000 60-sector table conflicts with the 2000 classification file** in six private-services groups. For example, the published row "Private personal services" carries exactly the total that the file assigns to hotels and restaurants. Both are stored as published; time series use the 240 list and are not affected. Checked by `aggregation:2000:240->60` (fails, explained by issue `2000-60-conflict`).

**1994 has no published link between its 229, 59 and 11 lists.** The grand totals are equal at all three levels, so a reconstruction can be checked by sums.

**1994's commodity table is close to model B but not identical.** The 1994 59-sector commodity by commodity table states the industry technology assumption. Applying model B to the 1994 make and use matrices gives the same grand total and the closest result of the models, but cells differ by up to 3.4 percent of the largest cell. PSA's exact procedure is not in the files. Checked by `model_B:1994` (fails, explained by issue `1994-transformation`).

**1990 is damaged.** The total output column and the total input row hold no values, final demand columns are almost empty, the make matrix diagonal is empty, and almost no large values survive in the matrices. A Lotus macro note in the imports file suggests the values were formulas whose results were lost when the files were converted. The tables are stored as published, coefficients cannot be computed, and time series that include 1990 carry warnings.

**Concepts and conventions change between years.**

- Units are thousand pesos up to 2000 and million pesos from 2006.
- Imports are negative entries in 1994 and 2000, and positive numbers that are subtracted from 2006.
- Depreciation and operating surplus are separate rows up to 2012; 2018 gives only gross operating surplus.
- Capital formation is one column up to 2000 and is split by type of asset from 2006; valuables appear only in 2018.
- The layout is stated as commodity by commodity for 1994, is industry by industry for 2018, and is not stated for 2000, 2006 and 2012.
- The 2018 supply total is labelled purchasers' prices, but it equals domestic production plus imports, with no margin or tax columns.

## How io-ph stores the data

The principle is that a harmonized number never replaces a published one. io-ph stores what PSA published, describes it, and computes harmonized views when they are asked for, with every view traceable to the cells and mapping rows it used. Each layer is a parquet file in `data/processed`, described column by column in [`docs/reference/data-model.md`](../reference/data-model.md).

| Layer | File | Holds |
| --- | --- | --- |
| Raw cells | `raw_cells.parquet` | every non-empty cell exactly as stored, with its role; any sheet can be rebuilt from it |
| Values | `values.parquet` | one row per published value, linked to its raw cell |
| Table register | `tables.parquet` | year, kind, axes, unit, what the file states about price basis and method |
| Item register | `items.parquet` | every row and column item, with its standard concept |
| Vocabulary | `vocabulary.parquet` (from `concordance/vocabulary.csv`) | native codes of rows and columns that are not sectors, mapped to standard concepts and signs |
| Sector register | `sectors.parquet` | every published sector list, with names, 2018 activity names, 1977 PSIC codes of 1994 and published parents |
| Concordance | `concordance_units.parquet` (from `concordance/units.csv`) | content units and their sector in each year |
| Issues and checks | `issues.parquet`, `checks.parquet` | known data problems, and the checks that found them |

When tables are summed into groups, flows are summed first and ratios recomputed afterwards (coefficients and inverses are never summed), and some items collapse in one direction only: depreciation plus operating surplus gives 2018's gross operating surplus, but 2018 cannot be split back.

## Options for collapsible codes

These were set out as options rather than one plan; the repository implements the most detailed grouping without splitting and the tolerant rule, and leaves the others open.

- **Most detailed grouping without splitting** (implemented: `strict` rule). Connected groups of sectors linked through shared content.
- **Ignoring small moved activities** (implemented: `tolerant` rule). Small activities stay in their old sector; no group is ever empty in a year.
- **Splitting with weights** (not implemented). For example, divide 2012 education into public and private using 2006 and 2018 shares. Finer series, with estimated values in a separate, flagged layer.
- **More than one collapse path** (not implemented). An activity path and an institution path over the same detailed lists.
- **Choice of reference tree** (open). The Philippine Standard Industrial Classification 2009, the 2018 tree, or a new tree for io-ph.
