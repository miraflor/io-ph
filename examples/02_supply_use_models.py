"""Compare the four Eurostat transformations of the 2018 supply and use tables with PSA's table.

Run from the repository root after `io-ph build`:  python examples/02_supply_use_models.py
"""
import numpy as np

import io_ph

db = io_ph.open(missing="zero")
s = db.sut(2018)
pub = db.transactions(2018)

print("product balance (supply minus use), largest:", float(np.abs(s.product_balance()).max()))
for model in "ABCD":
    t = s.to_io(model)
    rel = np.abs(t.Z.values - pub.Z.values).max() / np.abs(pub.Z.values).max()
    print(f"model {model}: axes {t.meta['row_axis']:<8} negative cells {t.meta['negative_cells']:>6} "
          f"largest difference from PSA's table, relative: {rel:.2e}")

# 1994: the make matrix and the commodity by industry use matrix at 59 sectors.
s94 = db.sut(1994)
pub94 = db.transactions(1994, 59)
for model in "ABD":
    t = s94.to_io(model)
    rel = np.abs(t.Z.values - pub94.Z.values).max() / np.abs(pub94.Z.values).max()
    print(f"1994 model {model}: relative difference from the published commodity table {rel:.4f}")
