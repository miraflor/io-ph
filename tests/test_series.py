"""Tests of the concordance and of stitched time series."""
import itertools

import numpy as np
import pytest

from io_ph.harmonize import YEARS


def test_concordance_is_valid(db):
    assert db.concordance.validate() == []


def test_single_year_gives_its_own_sector_count(db):
    for y, n in {1990: 177, 1994: 229, 2000: 240, 2006: 240, 2012: 65, 2018: 240}.items():
        assert db.concordance.count([y]) == n


def test_counts_match_stored_combinations(db):
    c = db.combinations().set_index("combination")
    for combo in ("1994-2000-2006-2018", "2012-2018", "1990-1994-2000-2006-2012-2018"):
        yrs = [int(x) for x in combo.split("-")]
        assert db.concordance.count(yrs, "strict") == c.loc[combo, "groups_strict"]
        assert db.concordance.count(yrs, "tolerant") == c.loc[combo, "groups_tolerant"]


def test_known_frontier_values(db):
    c = db.combinations().set_index("combination")
    assert c.loc["1994-2000-2006-2018", "groups_strict"] == 166
    assert c.loc["1994-2000-2006-2018", "groups_tolerant"] == 177
    assert c.loc["1990-1994-2000-2006-2012-2018", "groups_strict"] == 38


def test_tolerant_never_coarser_than_strict(db):
    c = db.combinations()
    assert (c.groups_tolerant >= c.groups_strict).all()


@pytest.mark.parametrize("rule", ["strict", "tolerant"])
def test_every_sector_in_exactly_one_group(db, rule):
    g = db.concordance.groups([1994, 2000, 2006, 2018], rule)
    for y, n in {1994: 229, 2000: 240, 2006: 240, 2018: 240}.items():
        m = g.mapping[g.mapping.year == y]
        assert len(m) == n and m.position.is_unique
        # every group has at least one sector in every year
        assert set(m.group_id) == set(g.groups.group_id)


def test_series_preserves_totals(db):
    ts = db.series([1994, 2000, 2006, 2018], "tolerant")
    for y in ts.years:
        pub = db.transactions(y)
        f = pub.meta["to_million"]
        h = ts.transactions(y)
        gids = list(ts.groups.group_id)
        assert np.isclose(h.Z.values.sum(), pub.Z.values.sum() * f, rtol=1e-12)
        assert np.isclose(h.data.loc[gids, "total_output"].sum(), pub.x.sum() * f, rtol=1e-9)
        assert h.meta["output_gap_max"] < 1e-6 * h.data.loc[gids, "total_output"].max()


def test_series_inverse_is_finite(db):
    ts = db.series([2006, 2012, 2018], "strict")
    for y in ts.years:
        L = ts.inverse(y).Z.values
        assert np.isfinite(L).all() and (np.diag(L) >= 1).all()


def test_series_refuses_1990_coefficients(db):
    ts = db.series([1990, 2018])
    with pytest.raises(ValueError):
        ts.coefficients(1990)


def test_panel_shape(db):
    ts = db.series([2006, 2018], "strict")
    p = ts.panel("total_output")
    assert list(p.columns) == ["label", 2006, 2018]
    assert len(p) == len(ts.groups)


def test_harmonized_sut_2018(db):
    ts = db.series([2006, 2018], "strict")
    s = ts.sut(2018)
    assert s.V.shape == (len(ts.groups), len(ts.groups))
    d = s.to_io("D")
    # model D on the aggregated tables equals the aggregated model D table only approximately,
    # but totals must agree exactly
    assert np.isclose(d.Z.values.sum(), ts.transactions(2018).Z.values.sum(), rtol=1e-9)
