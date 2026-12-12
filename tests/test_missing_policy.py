"""Missing observations, zero, dash and Excel errors must not become interchangeable."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from io_ph.matrices import Table, coefficients, leontief, output_multipliers
from io_ph.store import Database


def table(source="published"):
    rows = pd.DataFrame({"position": [1, 2], "code": ["a", "b"],
                         "label": ["A", "B"], "role": ["sector", "sector"]})
    cols = pd.DataFrame({"position": [1, 2, 3], "code": ["a", "b", "x"],
                         "label": ["A", "B", "Output"], "role": ["sector", "sector", "other"],
                         "concept": ["sector", "sector", "total_output"]})
    values = pd.DataFrame({"row_pos": [1, 1, 2, 1, 2], "col_pos": [1, 2, 2, 3, 3],
                           "value": [0., np.nan, np.nan, 5., 5.],
                           "value_text": [None, "-", "#VALUE!", None, None]})
    return Table.from_long({"source": source, "kind": "transactions"}, rows, cols, values)


def test_default_preserves_missing_and_explicit_zero_preserves_errors():
    t = table()
    assert t.Z.at["a", "a"] == 0
    assert np.isnan(t.Z.at["a", "b"])  # dash
    assert np.isnan(t.Z.at["b", "a"])  # absent cell
    assert np.isnan(t.Z.at["b", "b"])  # error
    zero = t.numeric(missing="zero")
    assert zero.at["a", "b"] == zero.at["b", "a"] == 0
    assert np.isnan(zero.at["b", "b"])
    assert np.isnan(t.data.at["a", "b"])  # original not modified
    assert t.to_wide(labels=False, include_text=True).at["a", "b"] == "-"
    assert t.to_wide(labels=False, include_text=True).at["b", "b"] == "#VALUE!"
    with pytest.raises(ValueError, match="missing must"):
        t.numeric(missing="guess")


def test_derived_missing_is_never_zero_filled():
    t = table("computed")
    assert np.isnan(t.numeric(missing="zero").at["a", "b"])
    assert np.isnan(t.numeric(missing="zero").at["b", "a"])
    assert np.isnan(output_multipliers(t).loc["a"])


def test_error_propagates_and_prevents_inverse():
    t = table()
    t.meta["missing_policy"] = "zero"
    a = coefficients(t)
    assert a.Z.at["a", "b"] == 0
    assert np.isnan(a.Z.at["b", "b"])
    with pytest.raises(ValueError, match="non-finite"):
        leontief(a)
    # zero output with incomplete inputs is not evidence of an absent industry
    t.data.loc["b", "x"] = 0
    assert np.isnan(coefficients(t).Z.at["b", "b"])


def test_single_dash_at_an_item_crossing_is_a_text_value():
    """The build keeps a lone "-" at an item crossing as text; lines of separators stay separators."""
    from io_ph.build.parse import parse_table
    from io_ph.build.specs import TableSpec

    spec = TableSpec(year=2099, level=2, kind="transactions", path="x.xlsx", sheet=0,
                     row_axis="industry", col_axis="industry", code_row=0, name_row=0,
                     row_code_col=0, row_label_col=None, first_row=1, first_col=1,
                     n_sector_rows=2, n_sector_cols=2)
    grid = pd.DataFrame([
        ["code", "a", "b"],
        ["a", 1.0, "-"],
        ["b", " - ", "#VALUE!"],
        [None, "----", "-"],  # a drawing line below the table, not at an item crossing
    ], dtype=object)
    p = parse_table(spec, Path("."), {("x.xlsx", 0): grid})
    texts = {(r.row_pos, r.col_pos): r.value_text for r in p.values.itertuples() if r.value_text is not None}
    assert texts == {(1, 2): "-", (2, 1): "-", (2, 2): "#VALUE!"}
    assert p.values.loc[p.values.value_text.notna(), "value"].isna().all()  # never stored as 0
    roles = {(r.row, r.col): r.role for r in p.cell_roles.itertuples()}
    assert roles[(2, 3)] == roles[(3, 2)] == roles[(3, 3)] == "value"
    assert roles[(4, 2)] == roles[(4, 3)] == "separator"


def test_2018_errors_and_dashes_have_different_numeric_meanings(db):
    strict = Database(db.path)
    assert strict.missing == "preserve"
    a = db.coefficients(2018, 240, "published")
    t = db.transactions(2018, 240)
    for src_row in (252, 254):
        ar = a.rows.loc[a.rows.src_index.eq(src_row), "key"].item()
        ac = a.cols.loc[a.cols.src_index.eq(212), "key"].item()
        tr = t.rows.loc[t.rows.src_index.eq(src_row), "key"].item()
        tc = t.cols.loc[t.cols.src_index.eq(212), "key"].item()
        assert a.to_wide(labels=False, include_text=True).at[ar, ac] == "#VALUE!"
        assert np.isnan(a.numeric(missing="zero").at[ar, ac])
        assert t.to_wide(labels=False, include_text=True).at[tr, tc] == "-"
        assert np.isnan(t.numeric(missing="preserve").at[tr, tc])
        assert np.isnan(strict.transactions(2018, 240).W.at[tr, tc])
        assert t.numeric(missing="zero").at[tr, tc] == 0
    issue = db.issues.set_index("issue_id").loc["2018-coefficient-errors", "handling"]
    assert "retain NaN" in issue


def test_numeric_comparison_fails_on_missing_values():
    from io_ph.build.checks import _absolute, _rel
    a, b = np.array([1., np.nan]), np.array([1., 0.])
    assert np.isinf(_absolute(a, b)) and np.isinf(_rel(a, b))


def test_policy_is_named_where_a_user_or_an_assistant_meets_it():
    """The inverse error names the explicit zero policy, and the MCP instructions name the active policy."""
    t = table()  # default policy: the dash cell stays missing
    with pytest.raises(ValueError, match='missing="zero"'):
        leontief(coefficients(t))
    t.meta["missing_policy"] = "zero"  # the remaining missing cell is an Excel error: no hint
    with pytest.raises(ValueError) as err:
        leontief(coefficients(t))
    assert 'missing="zero"' not in str(err.value)
    from io_ph.mcp_server import instructions
    assert 'missing="preserve"' in instructions("preserve") and 'missing="zero"' in instructions("zero")
