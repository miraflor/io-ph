"""Compare numeric economic outputs with the original committed data.

CI supplies the immutable initial commit. Local runs without it skip only this
historical comparison, never the normal data checks or independent cell audit.
Both stores are queried with the same explicit zero convention and code so the
comparison isolates changes to the underlying data and identifiers.
"""
import os
import subprocess

import numpy as np
import pandas as pd
import pytest

from io_ph import config
from io_ph.store import Database


@pytest.fixture(scope="module")
def original_db(tmp_path_factory):
    sha = os.environ.get("IO_PH_BASELINE_SHA")
    if not sha:
        pytest.skip("set IO_PH_BASELINE_SHA to enable comparison against an archived Git commit")
    path = tmp_path_factory.mktemp("baseline-store")
    names = subprocess.check_output(["git", "ls-tree", "--name-only", f"{sha}:data/processed"],
                                    cwd=config.REPO_ROOT, text=True).splitlines()
    parquet = [n for n in names if n.endswith(".parquet")]
    assert len(parquet) == 14
    for name in parquet:
        (path / name).write_bytes(subprocess.check_output(
            ["git", "show", f"{sha}:data/processed/{name}"], cwd=config.REPO_ROOT))
    return Database(path, missing="zero")


def test_numeric_source_values_unchanged(db, original_db):
    key = ["table_id", "src_row", "src_col"]
    def numeric(d):
        v = d._load("values")
        return v.loc[v.value.notna(), key + ["value"]].sort_values(key).reset_index(drop=True)
    pd.testing.assert_frame_equal(numeric(db), numeric(original_db), check_dtype=False, check_exact=True)
    for name in ("sectors", "concordance_units", "vocabulary", "combinations"):
        pd.testing.assert_frame_equal(db._load(name), original_db._load(name), check_dtype=False, check_exact=True)
    for tid in original_db.tables.table_id:
        a, b = db.table(table_id=tid), original_db.table(table_id=tid)
        assert a.rows.key.is_unique and a.cols.key.is_unique, tid
        # Deliberately compare by printed position; text codes were corrected.
        np.testing.assert_array_equal(a.data.to_numpy(), b.data.to_numpy(), err_msg=tid)


@pytest.mark.parametrize("rule", ["strict", "tolerant"])
@pytest.mark.parametrize("years", [[1994, 2000, 2006, 2018], [1990, 1994, 2000, 2006, 2012, 2018]])
def test_harmonized_outputs_unchanged(db, original_db, rule, years):
    a, b = db.series(years, rule), original_db.series(years, rule)
    pd.testing.assert_frame_equal(a.mapping, b.mapping, check_dtype=False)
    pd.testing.assert_frame_equal(a.groups, b.groups, check_dtype=False)
    for y in years:
        pd.testing.assert_frame_equal(a.transactions(y).data, b.transactions(y).data,
                                      check_exact=False, rtol=1e-12, atol=1e-8)
        if y != 1990:
            pd.testing.assert_frame_equal(a.coefficients(y).data, b.coefficients(y).data,
                                          check_exact=False, rtol=1e-12, atol=1e-12)
            pd.testing.assert_frame_equal(a.inverse(y).data, b.inverse(y).data,
                                          check_exact=False, rtol=1e-10, atol=1e-10)
    for measure in ("total_output", "value_added_total", "exports", "imports"):
        pd.testing.assert_frame_equal(a.panel(measure), b.panel(measure),
                                      check_exact=False, rtol=1e-12, atol=1e-8)


@pytest.mark.parametrize("year,model", [(1994, "B"), (2018, "D")])
def test_sut_numeric_outputs_unchanged(db, original_db, year, model):
    a, b = db.sut(year), original_db.sut(year)
    for name in ("V", "U", "fd", "imports", "va"):
        np.testing.assert_array_equal(getattr(a, name).to_numpy(), getattr(b, name).to_numpy(), err_msg=name)
    np.testing.assert_allclose(a.to_io(model).data.to_numpy(), b.to_io(model).data.to_numpy(), rtol=1e-12, atol=1e-8)
