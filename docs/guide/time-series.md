# Stitching a time series

This guide explains how to build a time series from the PSA benchmark years, what the output contains, and how to read it. The method behind it is in [harmonization](../methods/harmonization.md); the reasons for the counts are in [report 03](../reports/03-time-series-frontier.md).

## Choosing years and a rule

Start with the frontier: the most detailed combination for each series length.

```bash
io-ph frontier
io-ph frontier --rule tolerant
io-ph combos --without-2012 --min-years 4
```

Then decide between the rules:

- `strict`: every group is an exact sum of whole published sectors in every year.
- `tolerant`: small activities that moved between sectors stay in their old sector; more groups, with a small misplacement listed in the mapping.

Some useful choices:

| Purpose | Years | Groups (strict / tolerant) |
| --- | --- | --- |
| Long and detailed | 1994, 2000, 2006, 2018 | 166 / 177 |
| Every benchmark year with values | 1994, 2000, 2006, 2012, 2018 | 42 / 53 |
| Recent and detailed | 2006, 2018 | 209 / 214 |
| Recent, with 2012 | 2006, 2012, 2018 | 55 / 61 |

## What a series contains

```bash
io-ph --missing zero series 1994,2000,2006,2018 --rule tolerant -o out/series
```

| File | Content |
| --- | --- |
| `groups.csv` | one row per group: `group_id`, `label` (names of its sectors in the latest year), `units`, and the sector codes of each year (`sectors_1994`, ...) |
| `mapping.csv` | one row per published sector of every year: its group, and for the tolerant rule the small activities counted in it although they belong elsewhere (`minor_units_left`) |
| `transactions_<year>.csv` | harmonized transaction table of the year, million pesos |
| `coefficients_<year>.csv` | technical coefficients computed from it |
| `inverse_<year>.csv` | Leontief inverse computed from the coefficients |
| `panel_<measure>.csv` | one measure for every group and year |
| `series.json` | years, rule, number of groups, unit, warnings per year, skipped items |

Use `-f parquet`, `-f json` or `-f xlsx` for other formats.

## The layout of a harmonized table

Rows: the groups (`G001`, `G002`, ...), then `compensation`, `gos` and `net_taxes`, then `intermediate_inputs_total`, `value_added_total` and `total_input`.

Columns: the groups, then `household_consumption`, `government_consumption`, `gfcf`, `inventories_valuables`, `exports`, then `imports` (positive, subtracted), `intermediate_demand_total`, `final_demand_gross` and `total_output`.

Totals are computed from the parts: `total_output = intermediate_demand_total + final_demand_gross − imports`, and `total_input = intermediate_inputs_total + value_added_total`.

## Why final demand and value added are shortened

Different years print final demand and value added in different detail. 2006 splits capital formation into construction, durable equipment, breeding stock and orchard development, and intellectual property products; 1994 prints one column. 2018 prints gross operating surplus; older years print depreciation and operating surplus apart. A series can only show what every year provides, so each native item is mapped to a coarse concept through the `series_concept` column of `concordance/vocabulary.csv`:

| Series concept | Native items it collects |
| --- | --- |
| `household_consumption` | PCE, HFCE, household final consumption expenditure |
| `government_consumption` | GCE, GGCE, GFCE |
| `gfcf` | GFCF; construction, durable equipment, breeding stock, intellectual property products |
| `inventories_valuables` | changes in stocks or inventories, valuables |
| `exports` | E, EXP, exports of goods, exports of services, exports of goods and services |
| `imports` | M, (M), imports of goods, of services, of goods and services, with the sign that makes them positive |
| `compensation` | C, CE, COE |
| `gos` | D, DEPN, CFC, OS, OVA, GOS |
| `net_taxes` | IT-S, T-S |

The detailed items stay available in the year tables (`db.transactions(2006)`).

## Checking a series

Every harmonized table carries `output_gap_max` (computed total output against the published one, summed into groups) and `balance_gap_max` (total input against total output) in its metadata, and copies the warnings of its source table.

```python
ts = db.series([1994, 2000, 2006, 2018], "tolerant")
for y in ts.years:
    t = ts.transactions(y)
    print(y, t.meta["output_gap_max"], t.meta["balance_gap_max"], t.meta["warnings"])
```

For 1994 to 2018 both gaps are zero up to rounding. A series that includes 1990 produces the 1990 transaction table with large gaps and warnings, and refuses to compute 1990 coefficients, because 1990 prints neither total output nor total input.

## Reading values with care

A consistent group is a statement about classification, not about values. Before reading a series, look at the issues of its years (`io-ph issues --year 2018 --full`). These matter most for time series:

- Some 2018 240-level values look implausible (bakery products, malt liquors, cigarettes, coffee roasting). In a series these sectors are often in groups of their own, so the break shows directly; summing food, beverages and tobacco reduces the effect.
- Semiconductors and other electronic components fall from 9.9 percent of all output in 2006 to 1.3 percent in 2018, for a reason not established.

## Panels

```bash
io-ph --missing zero panel 1994,2000,2006,2018 value_added_total --rule tolerant -o va.csv
```

Measures: `total_output`, `intermediate_demand_total`, `final_demand_gross`, `household_consumption`, `government_consumption`, `gfcf`, `inventories_valuables`, `exports`, `imports`, `compensation`, `gos`, `net_taxes`, `value_added_total`, `intermediate_inputs_total`, `total_input`. All in million pesos at current prices: the PSA tables are not deflated, so growth in a panel mixes volume and price changes.
