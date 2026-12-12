# Harmonizing sectors across years

This page explains how io-ph decides which sectors of different years can be compared, and how it sums each year into common groups. Implemented in `src/io_ph/harmonize.py` (`Concordance`, `Grouping`) and `src/io_ph/series.py` (`TimeSeries`). The concordance itself is the editable file [`concordance/units.csv`](https://github.com/miraflor/io-ph/blob/main/concordance/units.csv); editing is covered in [the concordance guide](../guide/editing-the-concordance.md).

## The question

For a chosen set of years, what is the most detailed set of groups such that every year's published sectors add up into the groups exactly, using whole sectors only?

"Exactly" matters. Splitting a published sector between groups would need an estimate (how much of 1994's "Vegetables" is onions?), and io-ph keeps estimates out of the default series.

## Content units

The sector lists of different years do not line up: the 240 sectors of 2000, 2006 and 2018 have the same count but different content and order. So io-ph describes the content of the economy with a finer, common list of **content units**, and records for each unit the sector that holds it in each year.

Most units are 2018 sectors. A unit is divided further where an older year is more detailed: 2018 has one motor vehicle sector, while 2000 separates assembly, rebuilding and parts, so the concordance has a unit for each of them, all in 2018 sector 155 but each in its own 2000 sector. There are 310 units.

Examples of how units sit in sectors:

- The unit "Palay" sits in sector 1 in every year.
- The unit "Onion" sits in 2018 sector 20 (Onion), in 2006 sector 20 (Other agricultural crops), in 2000 sector 7 (Other vegetables, tubers and root crops), in 1994 sector 3 (Vegetables), in 1990 sector 3 (Vegetables, tubers and root crops) and in 2012 sector 6 (Other crops).

## From units to groups

Two sectors of different years are **linked** when they hold a common unit. Each connected set of linked sectors becomes one **group**.

Why this gives the answer: a group contains whole sectors in every chosen year (a sector is never cut), so every year sums into it exactly. And no finer grouping can do that: if two sectors share content, any grouping that keeps both whole must put them in the same group, and so must every sector linked to them in turn.

Technically, the groups are the connected components of the overlap graph between sectors. io-ph finds them with a union-find structure over units: for every chosen year, the units held by the same sector are joined; units that end up joined form one group.

Example where detail survives: Palay is its own sector in every year, so it is its own group even across all six years. Example where detail is lost: 2012 has a single sector "Other crops", so with 2012 in the series every crop other than palay, corn, coconut, sugarcane and banana falls into one group (17 of the 2018 sectors).

A single year gives back its own sector list (tested: 177, 229, 240, 240, 65 and 240 groups).

## The strict and tolerant rules

Some links exist only because a small activity moved between sectors. Silver mining, for example, sits in "Gold and other precious metal ores" in 2018 but in "Other metallic mining" in 2000 and 2006; that single link joins gold mining with other metallic mining for any series that combines 2018 with those years.

- **Strict** uses every link. Every group is an exact sum in every year.
- **Tolerant** ignores links made only by units flagged `minor` in the concordance. Such a unit stays inside its old host sector, so an unquantified amount of output may be counted in the wrong group in some years. The tolerant rule never leaves a group without content in a chosen year: if ignoring a link would leave a group empty in some year, the group is joined to the group that holds its content in that year, starting with the most recent year. The `mapping` of a tolerant series lists, for every sector, the minor units left inside it (`minor_units_left`).

Minor units flagged in the draft concordance include silver mining, virgin coconut oil, plastic footwear, plastic furniture, plastic toys, printing ink, reproduction of recorded media, office machinery, electromedical equipment, ophthalmic goods, recycling, gas distribution, software publishing, sound recording, veterinary activities, public welfare and two kinds of repair.

## Summing a year into groups

For each year, io-ph takes the most detailed published transaction table and an aggregation matrix *S* with one row per group and a 1 where a sector belongs to the group.

- Intermediate flows: `Z* = S Z S'`
- Final demand: `F* = S F`
- Value added: `W* = W S'`
- Output: `x* = S x`

Final demand columns and value added rows are first mapped to a short list that every year can provide, using the `series_concept` of the vocabulary (see [the time series guide](../guide/time-series.md)). Coefficients and the Leontief inverse are then computed from `Z*` and `x*`, never by summing ratios.

Every harmonized table records in its metadata `output_gap_max`, the largest difference between the total output computed from the parts and the published total output summed into groups, and `balance_gap_max`, the largest difference between total input and total output. The output gap is unavailable (null) when published output is missing, as in 1990; the incomplete year is retained for inspection but masked in panels.

## Counting combinations

The number of groups for every combination of two or more years is in `combinations.parquet` (`io-ph combos`, `io-ph frontier`). The results and their reasons are discussed in [report 03](../reports/03-time-series-frontier.md).

## What the method does not do

- It does not estimate. A finer series that splits coarse sectors with weights from neighbouring years is possible, but would be a separate, flagged layer; it is not implemented.
- It does not check definitions behind names. The concordance was built from names (and the 1977 PSIC codes of 1994); two sectors with the same name in different years are assumed to hold the same content unless the notes say otherwise.
- It does not deflate monetary flows or reconcile commodity-by-commodity and industry-by-industry accounting conventions.
- It does not fix values. A consistent group can still show a break in its values (see the issues `2018-implausible-values` and `electronics-break`).
