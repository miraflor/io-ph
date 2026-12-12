"""Cross-year concordance and the groups that make a time series consistent.

The question this module answers
--------------------------------
For a chosen set of years, what is the most detailed set of groups such that every year's
published sectors add up into the groups exactly, using whole sectors only?

How the answer is found
-----------------------
1. **Content units.** The concordance (``concordance/units.csv``) describes the economy
   with 310 small pieces of content, mostly the 2018 sectors, divided further where an
   older year has more detail. For every unit it records the sector that holds it in each
   year. Example: the unit "Palay" sits in sector 1 in every year; the unit "Onion" sits
   in 2018 sector 20 but inside "Vegetables" (sector 3) in 1994.
2. **Links.** Two sectors of different years are linked when they hold a common unit.
3. **Groups.** Each connected set of linked sectors becomes one group. A group is made of
   whole sectors in every chosen year, so every year can be summed into it exactly, and no
   finer grouping has that property. (Technically: connected components of the overlap
   graph, found with a union-find structure over units.)

A case where this keeps detail: Palay is its own sector in every year, so it stays its own
group even across all six years. A case where it loses detail: 2012 has one sector "Other
crops", so whenever 2012 is included, every crop other than palay, corn, coconut, sugarcane
and banana falls into one group.

Two rules
---------
* ``strict`` uses every link.
* ``tolerant`` ignores links made only by units flagged ``minor`` (small activities that
  moved between sectors, such as silver mining or plastic footwear). Such a unit stays
  inside its old host sector, which places a small amount of output in the wrong group in
  some years. The rule never leaves a group without content in any chosen year: if a
  group would be empty in a year, it is joined to the group that holds its content there,
  starting with the most recent year.
"""
from __future__ import annotations

import collections
import itertools
from dataclasses import dataclass

import numpy as np
import pandas as pd

YEARS = [1990, 1994, 2000, 2006, 2012, 2018]
FINEST = {1990: 177, 1994: 229, 2000: 240, 2006: 240, 2012: 65, 2018: 240}


def _num(code):
    """Integer value of a numeric code ("001" -> 1) so that code formats do not matter."""
    s = str(code).strip()
    return int(float(s)) if s.replace(".", "", 1).isdigit() else s


class _UnionFind:
    """Minimal union-find (disjoint sets) with path halving."""

    def __init__(self, items):
        self.p = {i: i for i in items}

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[ra] = rb


@dataclass
class Grouping:
    """Groups for one combination of years under one rule.

    Attributes
    ----------
    years : list[int]
    rule : str
    groups : DataFrame    one row per group: ``group_id``, ``label`` (names of its sectors in
                          the latest year), ``n_units``, ``units`` and ``sectors_<year>``
    mapping : DataFrame   one row per (year, sector): ``group_id`` and, for the tolerant
                          rule, ``minor_units_left`` (small activities counted in this
                          sector although they belong elsewhere)
    """

    years: list
    rule: str
    groups: pd.DataFrame
    mapping: pd.DataFrame

    def S(self, year: int) -> pd.DataFrame:
        """Aggregation matrix of a year: groups (rows) by sector codes (columns), 0 or 1.

        Summing a year's table into groups is ``S Z S'`` for the intermediate block,
        ``S F`` for final demand and ``W S'`` for value added.
        """
        m = self.mapping[self.mapping.year == year].sort_values("position")
        gids = list(self.groups.group_id)
        S = pd.DataFrame(0.0, index=gids, columns=list(m.code))
        for code, g in zip(m.code, m.group_id):
            S.loc[g, code] = 1.0
        return S


class Concordance:
    """The concordance with sector positions resolved against the sector register."""

    def __init__(self, units: pd.DataFrame, sectors: pd.DataFrame):
        self.units = units.reset_index(drop=True)
        self.sectors = sectors
        self.ids = list(self.units.unit_id)
        self.label = dict(zip(self.units.unit_id, self.units.unit_label))
        self.minor = set(self.units.loc[self.units.minor.astype(str).str.lower().isin(["yes", "true", "1"]), "unit_id"])
        # position of each unit's sector in each year (finest published list of that year)
        self.pos: dict[str, dict[int, int]] = {u: {} for u in self.ids}
        self.code_of: dict[int, dict[int, str]] = {}
        self.name_of: dict[int, dict[int, str]] = {}
        self.problems: list[str] = []
        if self.units.unit_id.duplicated().any() or self.units.unit_id.astype(str).str.strip().eq("").any():
            self.problems.append("unit_id must be unique and nonempty")
        for y in YEARS:
            sl = sectors[(sectors.year == y) & (sectors.level == FINEST[y])]
            by_num = {_num(c): int(p) for c, p in zip(sl.code, sl.position)}
            if len(by_num) != len(sl) or sl.position.duplicated().any():
                self.problems.append(f"{y}: duplicate sector codes or positions")
            self.code_of[y] = dict(zip(sl.position.astype(int), sl.code))
            self.name_of[y] = dict(zip(sl.position.astype(int), sl.name))
            col = f"code_{y}"
            for u, c in zip(self.units.unit_id, self.units[col]):
                p = by_num.get(_num(c))
                if p is None:
                    self.problems.append(f"unit '{u}': code '{c}' is not a {y} sector")
                else:
                    self.pos[u][y] = p
            missing = sorted(set(self.code_of[y]) - {self.pos[u].get(y) for u in self.ids})
            if missing:
                self.problems.append(f"{y}: sectors holding no unit: {[self.code_of[y][m] for m in missing]}")

    # ------------------------------------------------------------------ helpers
    def validate(self) -> list[str]:
        """Problems found while resolving the concordance (empty list = valid)."""
        return list(self.problems)

    def members(self, year: int) -> dict[int, list[str]]:
        """Units held by each sector of a year: {position: [unit ids]}."""
        m = collections.defaultdict(list)
        for u in self.ids:
            m[self.pos[u][year]].append(u)
        return m

    # ------------------------------------------------------------------ the grouping itself
    def _build(self, years, tolerant: bool):
        uf = _UnionFind(self.ids)
        kept, dropped = {}, collections.defaultdict(list)
        for y in years:
            for s, ms in self.members(y).items():
                k = [a for a in ms if a not in self.minor] if tolerant else list(ms)
                if not k:              # a sector made only of minor units keeps them
                    k = list(ms)
                for a in ms:
                    if a not in k:
                        dropped[a].append((y, s))
                kept[(y, s)] = k
                for a in k[1:]:
                    uf.union(k[0], a)
        if tolerant:
            keptset = {y: set() for y in years}
            for (y, s), k in kept.items():
                keptset[y].update(k)
            allkept = set().union(*keptset.values())
            changed = True
            while changed:
                changed = False
                comp = collections.defaultdict(set)
                for a in self.ids:
                    comp[uf.find(a)].add(a)
                for C in comp.values():
                    if not (C & allkept):
                        continue      # minor units dropped in every year stay inside their hosts
                    for y in sorted(years, reverse=True):
                        if not (C & keptset[y]):
                            for a in C:
                                for (yy, s) in dropped[a]:
                                    if yy == y:
                                        uf.union(kept[(y, s)][0], a)
                                        changed = True
                            break
                    if changed:
                        break
        return uf, kept

    def groups(self, years, rule: str = "strict") -> Grouping:
        """Groups for a combination of years under ``strict`` or ``tolerant`` rule."""
        years = sorted(set(int(y) for y in years))
        if not years:
            raise ValueError("give at least one year")
        if self.problems:
            raise ValueError("invalid concordance: " + "; ".join(self.problems))
        if rule not in ("strict", "tolerant"):
            raise ValueError("rule must be 'strict' or 'tolerant'")
        bad = [y for y in years if y not in YEARS]
        if bad:
            raise ValueError(f"years {bad} have no tables; available: {YEARS}")
        uf, kept = self._build(years, rule == "tolerant")
        latest = max(years)
        g = collections.defaultdict(lambda: {"units": [], "sectors": {y: [] for y in years}})
        for (y, s), k in kept.items():
            g[uf.find(k[0])]["sectors"][y].append(s)
        for a in self.ids:
            r = uf.find(a)
            if r in g:
                g[r]["units"].append(a)
        gl = list(g.values())
        for x in gl:
            for y in years:
                x["sectors"][y].sort()
        gl.sort(key=lambda x: (x["sectors"][latest][0], [x["sectors"][y] for y in years]))
        rows, maprows = [], []
        for i, x in enumerate(gl, 1):
            gid = f"G{i:03d}"
            rec = {"group_id": gid,
                   "label": " | ".join(self.name_of[latest][s] for s in x["sectors"][latest]),
                   "n_units": len(x["units"]), "units": ";".join(x["units"])}
            for y in years:
                rec[f"sectors_{y}"] = ";".join(self.code_of[y][s] for s in x["sectors"][y])
            rows.append(rec)
            for y in years:
                for s in x["sectors"][y]:
                    left = sorted(set(self.members(y)[s]) - set(kept[(y, s)]))
                    maprows.append({"year": y, "position": s, "code": self.code_of[y][s],
                                    "name": self.name_of[y][s], "group_id": gid,
                                    "minor_units_left": ";".join(left)})
        mapping = pd.DataFrame(maprows).sort_values(["year", "position"]).reset_index(drop=True)
        return Grouping(years=years, rule=rule, groups=pd.DataFrame(rows), mapping=mapping)

    def count(self, years, rule: str = "strict") -> int:
        """Number of groups for a combination (faster than building the full Grouping)."""
        years = sorted(set(int(y) for y in years))
        if not years or any(y not in YEARS for y in years):
            raise ValueError(f"give at least one available year: {YEARS}")
        if rule not in ("strict", "tolerant"):
            raise ValueError("rule must be 'strict' or 'tolerant'")
        if self.problems:
            raise ValueError("invalid concordance: " + "; ".join(self.problems))
        uf, kept = self._build(years, rule == "tolerant")
        return len({uf.find(k[0]) for k in kept.values()})

    def combinations(self) -> pd.DataFrame:
        """Group counts for every combination of two or more years, under both rules."""
        rows = []
        for k in range(2, len(YEARS) + 1):
            for c in itertools.combinations(YEARS, k):
                rows.append({"combination": "-".join(map(str, c)), "n_years": k, "span_years": c[-1] - c[0],
                             "includes_2012": 2012 in c, "includes_1990": 1990 in c,
                             "groups_strict": self.count(c, "strict"), "groups_tolerant": self.count(c, "tolerant")})
        return pd.DataFrame(rows).sort_values(["n_years", "groups_strict"], ascending=[False, False]).reset_index(drop=True)
