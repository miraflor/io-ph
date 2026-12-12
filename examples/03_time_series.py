"""Stitch a time series, read its groups, and compare output multipliers across years.

Run from the repository root after `io-ph build`:  python examples/03_time_series.py
"""
import pandas as pd

import io_ph

db = io_ph.open(missing="zero")

# What each series length allows.
c = db.combinations()
print(c[c.combination.isin(["1994-2000-2006-2018", "2006-2012-2018", "1990-1994-2000-2006-2012-2018"])])

# A long, detailed series.
ts = db.series([1994, 2000, 2006, 2018], rule="tolerant")
print(ts, "\n", ts.groups.head())

# Which published sectors form the group that contains 2018 sector 105 (printing)?
gid = ts.mapping[(ts.mapping.year == 2018) & (ts.mapping.code == "105")].group_id.iloc[0]
print(ts.mapping[ts.mapping.group_id == gid][["year", "code", "name"]])

# Output of every group in every year (million pesos at current prices).
out = ts.panel("total_output")
print(out.head())

# Output multipliers of every group, per year, on the same grouping.
mult = {y: io_ph.output_multipliers(ts.inverse(y)) for y in ts.years}
m = pd.DataFrame(mult)
m.insert(0, "label", ts.groups.set_index("group_id").label)
print(m.sort_values(2018, ascending=False).head(10))

# Everything in one folder.
paths = ts.export("out/series_1994_2018", fmt="csv")
print(f"wrote {len(paths)} files")
