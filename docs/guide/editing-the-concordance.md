# Editing the concordance and the vocabulary

The hand-maintained mapping files of io-ph are in `concordance/`. They are the only files a user is expected to edit. Every group count, group list and time series follows from them, so a correction there changes the results after the next build.

## concordance/units.csv

One row per content unit (310 rows). The method is explained in [harmonization](../methods/harmonization.md).

| Column | Meaning |
| --- | --- |
| `unit_id` | short identifier, unique (for example `onion`) |
| `unit_label` | description of the content |
| `minor` | `yes` for a small activity that the tolerant rule may leave in its old sector |
| `notes` | why a placement was chosen when it is an assumption |
| `code_1990` ... `code_2018` | code of the sector that holds the unit, in the most detailed list of each year |
| `name_1990` ... `name_2018` | the names of those sectors (for reading only; the build uses the codes) |
| `code_2018_80`, `code_2018_16` and names | published 2018 parents (for reading only) |

Rules the build enforces (`io-ph concordance check`):

- every code must be a sector of that year's most detailed list (codes are compared by their number, so `"007"`, `"7"` and `7` are the same);
- every sector of every year must hold at least one unit.

Rules the build cannot enforce, so they are yours:

- a unit should sit entirely inside one sector in each year. If an older sector holds only part of a unit's content, split the unit into two units;
- a unit should mean the same content in every year.

### Typical corrections

**Moving a unit.** If you find that the 2012 tables put computer programming in "Professional, Scientific and Technical Activities" (58) and not in "Communication" (52), change `code_2012` of the units `hwconsult`, `swconsult` and `dataproc` from 52 to 58, and update `notes`.

**Splitting a unit.** If 2006 turns out to separate two kinds of content that the concordance holds as one unit, copy the row, give the copy a new `unit_id`, and set the two rows' `code_2006` to the two 2006 sectors. Their codes in the other years stay the same.

**Flagging a small activity.** Set `minor` to `yes` for a unit whose placement differs between years only because a small activity moved. The tolerant rule then ignores the links made only by that unit.

After editing (install the `build` extra first):

```bash
io-ph build                      # validates, recomputes the counts, runs the checks
io-ph concordance check
io-ph frontier
python tools/generate_docs.py    # refreshes docs/data/combinations.md
```

## concordance/vocabulary.csv

One row per native code and label of a row or column that is not a sector, per year and table kind. The first build wrote it from the rules in `src/io_ph/build/vocab.py`; after that the CSV is the source of truth.

| Column | Meaning |
| --- | --- |
| `year`, `kind`, `axis`, `code`, `label` | the native item, as printed |
| `concept` | the most detailed standard meaning (for example `gfcf_construction`) |
| `series_concept` | the coarse meaning used by time series (for example `gfcf`); empty for totals and indicators |
| `item_role` | `component`, `total`, `indicator` or `other` |
| `sign` | 1, or -1 for imports printed as negative entries |
| `note` | why a mapping was chosen when it is an assumption |

If a new table brings a native item the vocabulary does not cover, the build prints it and treats it as `other`; add a row for it. The full current listing is in [the vocabulary reference](../reference/vocabulary.md).
