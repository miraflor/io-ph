"""Tests of the store and of the year tables: losslessness, identities, published vs computed."""
import numpy as np
import pandas as pd
import pytest

from io_ph import config


def test_summary(db):
    s = db.summary()
    assert s["years"] == [1990, 1994, 2000, 2006, 2012, 2018]
    assert s["tables"] == 47


def test_every_cell_of_interpreted_sheets_has_a_role(db):
    rc = db.raw_cells()
    interp = rc[rc.table_id != ""]
    assert (interp.role != "").all()
    # every value cell of the raw layer is a stored value, and the reverse
    assert (rc.role == "value").sum() == len(db._load("values"))


def test_raw_cells_rebuild_a_sheet_exactly(db):
    """Rebuild a whole sheet from the raw layer and compare it with a fresh read of the file."""
    tid = "2018_16_transactions"
    t = db.tables.set_index("table_id").loc[tid]
    fresh = pd.read_excel(config.raw_dir() / t["file"], sheet_name=0, header=None, engine="calamine")
    cells = db.raw_cells(table_id=tid)
    grid = {}
    for r in cells.itertuples():
        grid[(r.row - 1, r.col - 1)] = r.number if r.value_type == "number" else r.text
    for i in range(fresh.shape[0]):
        for j in range(fresh.shape[1]):
            v = fresh.iat[i, j]
            if pd.isna(v) or v == "":
                assert (i, j) not in grid
            elif isinstance(v, (int, float)):
                assert grid[(i, j)] == pytest.approx(float(v), rel=0, abs=0)
            else:
                assert grid[(i, j)] == v


@pytest.mark.parametrize("year,level", [(1994, 229), (1994, 59), (1994, 11), (2000, 240), (2000, 60), (2000, 11),
                                        (2006, 240), (2012, 65), (2018, 240), (2018, 80), (2018, 16)])
def test_total_input_equals_total_output(db, year, level):
    t = db.transactions(year, level)
    to, ti = t.col_by_concept("total_output").values, t.row_by_concept("total_input").values
    assert np.max(np.abs(to - ti)) <= 1e-6 * np.max(np.abs(to))


@pytest.mark.parametrize("year,level", [(1994, 229), (2000, 240), (2006, 240), (2012, 65), (2018, 240)])
def test_computed_coefficients_equal_published(db, year, level):
    pub = db.coefficients(year, level, "published").Z.values
    comp = db.coefficients(year, level).Z.values
    assert np.nanmax(np.abs(pub - comp)) < 1e-4


@pytest.mark.parametrize("year,level", [(1994, 229), (2000, 240), (2006, 240), (2018, 240)])
def test_computed_inverse_equals_published(db, year, level):
    pub = db.inverse(year, level, "published").Z.values
    comp = db.inverse(year, level).Z.values
    assert np.nanmax(np.abs(pub - comp)) < 1e-3


def test_model_d_reproduces_2018(db):
    d = db.sut(2018).to_io("D")
    pub = db.transactions(2018, 240)
    assert np.max(np.abs(d.Z.values - pub.Z.values)) <= 1e-9 * np.max(np.abs(pub.Z.values))
    assert d.meta["negative_cells"] == 0


def test_model_a_has_negative_cells_2018(db):
    a = db.sut(2018).to_io("A")
    assert a.meta["negative_cells"] > 0


def test_sut_product_balance_2018(db):
    s = db.sut(2018)
    bal = s.product_balance()
    assert np.max(np.abs(bal.values)) < 1.0  # million pesos; rounding only


def test_2018_aggregation_with_published_classification(db):
    f, c = db.transactions(2018, 240), db.transactions(2018, 80)
    sec = db.sector_list(2018, 240)
    codes = list(c.sector_rows.code)
    S = np.zeros((len(codes), 240))
    for j, p in enumerate(sec.parent_80):
        S[codes.index(p), j] = 1
    assert np.allclose(S @ f.Z.values @ S.T, c.Z.values, atol=1e-6)


def test_1990_inverse_is_refused(db):
    with pytest.raises(ValueError):
        db.inverse(1990)


def test_every_failed_check_is_explained(db):
    c = db.checks
    failed = c[~c.passed]
    assert (failed.explained_by_issue != "").all(), failed


def test_warnings_reach_tables(db):
    t = db.transactions(2018, 240)
    assert any("implausible" in w for w in t.meta["warnings"])


def test_units_conversion(db):
    t = db.transactions(2000, 11)
    m = t.in_million()
    assert m.meta["unit"] == "million pesos"
    assert np.isclose(m.Z.values.sum(), t.Z.values.sum() / 1000)


def test_issue_register_in_the_store_matches_the_code(db):
    """The stored issue register is the one in build/issues.py; rebuild the store after editing it."""
    from io_ph.build.issues import issue_register
    pd.testing.assert_frame_equal(db.issues.reset_index(drop=True), issue_register().reset_index(drop=True),
                                  check_dtype=False)
