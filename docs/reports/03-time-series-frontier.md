# How long and how detailed a time series the PSA files allow

12 December 2026

This report answers a second question: if every published cell is preserved, how long and how detailed a time series can be stitched from the PSA benchmark years? The counts come from the concordance in [`concordance/units.csv`](https://github.com/miraflor/io-ph/blob/main/concordance/units.csv) and are recomputed by every build (`io-ph combos`, `io-ph frontier`). The full list of combinations is in [`docs/data/combinations.md`](../data/combinations.md).

## Short answer

The longest detailed series covers 1990, 1994, 2000, 2006 and 2018 without 2012, with 133 to 142 consistent sectors. The 1990 values are incomplete, so the long series that can actually be used is 1994, 2000, 2006 and 2018, with 166 to 177 sectors. Any combination that includes 2012 falls to 64 sectors or fewer, and to 38 to 49 for all six years.

## How the counts were made

The question behind each count is: for a chosen set of years, what is the most detailed grouping that every year can be summed into, using whole published sectors only, so that no cell is split or estimated?

The content of every sector of every year is described with 310 content units. Most units are 2018 sectors, divided where an older year is more detailed (2000 separates motor vehicle assembly, rebuilding and parts, which 2018 combines). For every unit, the concordance records the sector that holds it in each year. Two sectors of different years are linked when they hold a common unit, and each connected set of linked sectors is one consistent group. The method is set out in [`docs/methods/harmonization.md`](../methods/harmonization.md) and implemented in `src/io_ph/harmonize.py`.

A case where the method keeps detail: Palay is its own sector in every year, so it stays a separate group even across all six years. A case where it loses detail: 2012 has a single "Other crops" sector, so whenever 2012 is in the series, all crops except palay, corn, coconut, sugarcane and banana become one group, which covers 17 of the 2018 sectors.

The strict rule uses every link. The tolerant rule ignores links that exist only because of small activities that moved between sectors, such as silver mining, plastic footwear, printing ink and recycling. Those activities stay inside their old sector, so an unquantified amount of output may be in the wrong group in some years, but no group is ever empty in any year.

## The longest and most detailed series

| Years in the series | Combination | Strict rule | Tolerant rule |
| --- | --- | --- | --- |
| 2 | 1994, 2000 | 217 | 219 |
| 2 | 2006, 2018 | 209 | 214 |
| 3 | 1994, 2000, 2006 | 190 | 196 |
| 3 | 2000, 2006, 2018 | 181 | 191 |
| 4 | 1994, 2000, 2006, 2018 | 166 | 177 |
| 5 | 1990, 1994, 2000, 2006, 2018 | 133 | 142 |
| 2 | 2012, 2018 | 61 | 62 |
| 3 | 2006, 2012, 2018 | 55 | 61 |
| 4 | 2000, 2006, 2012, 2018 | 47 | 58 |
| 5 | 1994, 2000, 2006, 2012, 2018 | 42 | 53 |
| 6 | all six benchmark years | 38 | 49 |

![Consistent sectors for every combination of benchmark years](img/frontier.png)

Without 2012, the counts are between 133 and 217; with 2012, they are between 38 and 64, whatever the length of the series. (The chart is drawn by `tools/make_frontier_chart.py`.)

## What limits the detail

**2012.** Even 2012 with 2018 alone gives only 61 groups: 2018's "other poultry, livestock and animals" sector joins 2012's livestock and poultry, and 2018's mining sectors overlap 2012's gold, chromite, other metallic and other mining sectors. With older years, older broad sectors join several 2012 sectors together.

**1990.** Adding 1990 to 1994 to 2018 removes 33 to 35 groups. 1990 combines many sectors that 1994 separates, for example all road transport, all electronics, slaughtering with meat processing, and bakery products with noodles. It also adds a year of classification without usable values, because its total output, total input and most final demand values are missing.

**Between 1994 and 2018**, the losses come from broad "other" sectors. The largest is 1994's "Other business services n.e.c.", which puts computer services, research and development, design, photography, call centers and other support services into one group (8 of the 2018 sectors). Other merges are vegetables with roots and tubers, cattle with other livestock, machine shops with general and special machinery, and road freight with transport support services and air transport (1994 records the support services inside freight and inside air transport). Of the 177 tolerant groups for 1994 to 2018, 127 are exactly one published sector in each year.

## Ways to get a longer or more detailed series

These are options, not a ranking.

- **Separate series.** A detailed series without 2012 (166 to 177 sectors over 1994 to 2018) and a coarse one with 2012 (42 to 53 sectors over 1994 to 2018, or 38 to 49 with 1990).
- **Estimated 2012 detail.** Divide each 2012 sector using the 2006 and 2018 structure, stored as a separate layer flagged as estimates. The 1994 to 2018 series could then keep the detail of the series without 2012. Not implemented.
- **Rule chosen per use.** Strict groups where sums must be exact; tolerant groups where a small misplacement is acceptable.
- **1990 for its sector list only**, not for values.

## Limits of these numbers

**The concordance is a draft.** It was built from sector names (plus the 1977 PSIC codes for 1994), and some placements are judgment calls; they are marked in the `notes` column of `concordance/units.csv`. Uncertain placements were tested (where 2012 put computer services, and where membership organizations sit), and the counts changed by one group.

**Consistent sectors do not mean consistent values.** Some 2018 240-level values look wrong next to the 2006 values from the same source.

| Sector | 2006 | 2018 |
| --- | --- | --- |
| Bakery products | 157 billion pesos | 1.85 trillion pesos (5.1% of all output) |
| Malt liquors | 33.1 billion pesos | 2.0 billion pesos |
| Cigarettes | 23.1 billion pesos | 5.4 billion pesos |

The 2018 supply table holds the same values, so they come from the published files, not from the parsing. Semiconductors and other electronic components also fall from 9.9 percent of all output in 2006 to 1.3 percent in 2018; the reason is not established. Both are in the issue register (`io-ph issues --full`).
