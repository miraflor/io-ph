"""Draw the chart used in docs/reports/03-time-series-frontier.md from the store.

Run: python tools/make_frontier_chart.py   (after `io-ph build`)
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import io_ph

c = io_ph.open().combinations()
fig, ax = plt.subplots(figsize=(8, 5), dpi=150)
colors = {False: "#2a6f97", True: "#c8553d"}
for has12 in (False, True):
    d = c[c.includes_2012 == has12]
    jitter = np.random.default_rng(1).uniform(-0.12, 0.12, len(d))
    lab = "with 2012" if has12 else "without 2012"
    ax.scatter(d.n_years - 0.08 + jitter * 0.5, d.groups_strict, s=28, color=colors[has12], label=f"{lab}, strict rule")
    ax.scatter(d.n_years + 0.08 + jitter * 0.5, d.groups_tolerant, s=28, facecolors="none", edgecolors=colors[has12],
               label=f"{lab}, tolerant rule")
ax.set_xlabel("Benchmark years in the series")
ax.set_ylabel("Consistent sectors")
ax.set_xticks(range(2, 7))
ax.set_ylim(0, 240)
ax.grid(axis="y", color="#dddddd")
ax.spines[["top", "right"]].set_visible(False)
ax.set_title("Consistent sectors for every combination of PSA benchmark years", fontsize=11)
ax.legend(frameon=False, fontsize=8, loc="upper right")
fig.tight_layout()
fig.savefig("docs/reports/img/frontier.png")
print("wrote docs/reports/img/frontier.png")
