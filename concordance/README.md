# Concordance files

These are the only files in the repository meant to be edited by hand.

- `units.csv`: the cross-year concordance. One row per content unit, with the sector that holds it in each benchmark year. It decides every group count and every time series.
- `vocabulary.csv`: standard concepts for rows and columns that are not sectors (final demand, value added, totals), with the sign that makes imports positive.

After editing, run `io-ph build` (it validates both files and recomputes everything) and `python tools/generate_docs.py`. The guide is in [`docs/guide/editing-the-concordance.md`](../docs/guide/editing-the-concordance.md).
