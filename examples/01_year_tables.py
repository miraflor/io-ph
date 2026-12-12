"""Read the tables of one year, compare published and computed coefficients, and export.

Run from the repository root after `io-ph build`:  python examples/01_year_tables.py
"""
import numpy as np

import io_ph
from io_ph.export import write_table

db = io_ph.open(missing="zero")

# The published 2018 transaction table at 240 industries.
t = db.transactions(2018)
print(t)                                   # one-line description
print("warnings:", t.meta["warnings"])     # known issues of this table

# Blocks of the table, with blanks read as zeros.
print("intermediate block:", t.Z.shape, " final demand columns:", list(t.F.columns))
print("value added rows:", list(t.W.index))

# Total output, and the identity total input = total output.
x = t.x
ti = t.row_by_concept("total_input")
print("largest gap between total input and total output:", float(np.max(np.abs(ti.values - x.values))))

# Coefficients and inverse: computed here, and as published.
a_comp, a_pub = db.coefficients(2018), db.coefficients(2018, source="published")
print("largest difference of coefficients:", float(np.nanmax(np.abs(a_comp.Z.values - a_pub.Z.values))))
l = db.inverse(2018)
mult = io_ph.output_multipliers(l).sort_values(ascending=False)
names = dict(zip(l.sector_cols.key, l.sector_cols.label))
print("highest output multipliers:")
for k, v in mult.head(5).items():
    print(f"  {names[k][:50]:<50} {v:.3f}")

# Older years: the unit differs, so convert before comparing.
t2000 = db.transactions(2000, level=11).in_million()
print(t2000.meta["unit"], "total output 2000:", round(float(t2000.x.sum())))

# Export in any format.
write_table(db.transactions(2018, level=16), "out/tt2018_16.xlsx")
write_table(db.inverse(2018, level=16), "out/l2018_16.csv")
print("wrote out/tt2018_16.xlsx and out/l2018_16.csv")
