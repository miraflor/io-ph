"""Regression tests that do not depend on the Parquet store or network access."""
import hashlib
import json
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from io_ph import config
from io_ph.build import pipeline
from io_ph.build.checks import value_mismatches
from io_ph.export import _clean, table_to_dict
from io_ph.harmonize import Concordance, FINEST, YEARS
from io_ph.matrices import assemble, coefficients, leontief
from io_ph.series import TimeSeries
from io_ph.store import Database


def test_source_files_match_documented_checksums():
    manifest = {}
    for line in (config.REPO_ROOT / 'docs/data/sources.md').read_text(encoding='utf-8').splitlines():
        m = re.match(r'^\| (.*?) \| (\d+) \| ([a-f0-9]{32}) \|', line)
        if m:
            manifest[m[1]] = (int(m[2]), m[3])
    root = config.raw_dir()
    actual = {p.relative_to(root).as_posix(): (p.stat().st_size, hashlib.md5(p.read_bytes()).hexdigest())
              for p in root.rglob('*') if p.is_file() and p.name.lower() not in ('readme.md', '.gitkeep')
              and not p.name.startswith('~$')}
    assert manifest and actual == manifest


def _table():
    return assemble({'kind': 'transactions', 'source': 'published'}, ['a'], ['A'], np.array([[2.0]]),
                    pd.DataFrame({'household_consumption': [3.0]}), np.array([0.0]),
                    pd.DataFrame([[3.0]], index=['compensation']))


def test_missing_output_is_not_zero_or_intermediate_input():
    t = _table()
    t.data.loc['a', 'total_output'] = np.nan
    t.data.loc['total_input', 'a'] = np.nan
    assert np.isnan(t.x.iloc[0])
    a = coefficients(t)
    assert np.isnan(a.Z.iloc[0, 0])
    with pytest.raises(ValueError, match='non-finite'):
        leontief(a)


def test_observed_output_and_inverse():
    t = _table()
    assert coefficients(t).Z.iloc[0, 0] == pytest.approx(0.4)
    assert leontief(coefficients(t)).Z.iloc[0, 0] == pytest.approx(1 / 0.6)


def test_infinite_checks_serialize_to_valid_json():
    v = _clean({'value': np.inf, 'missing': pd.NA, 'passed': np.bool_(False)})
    assert json.loads(json.dumps(v, allow_nan=False)) == {'value': None, 'missing': None, 'passed': False}
    t = _table()
    t.text = pd.DataFrame([{'row_key': 'a', 'col_key': 'a', 'text': 'note'}])
    t.data.loc['a', 'a'] = np.inf
    d = json.loads(json.dumps(table_to_dict(t), allow_nan=False))
    assert d['data'][0][0] is None and d['text'][0]['text'] == 'note'


def test_value_audit_compares_coordinates_and_values():
    raw = pd.DataFrame([{'table_id': 't', 'row': 1, 'col': 2, 'role': 'value', 'number': 10., 'text': None, 'value_type': 'number'},
                        {'table_id': 't', 'row': 2, 'col': 2, 'role': 'value', 'number': np.nan, 'text': ' note\n', 'value_type': 'text'}])
    values = pd.DataFrame([{'table_id': 't', 'src_row': 1, 'src_col': 2, 'value': 10., 'value_text': None},
                           {'table_id': 't', 'src_row': 2, 'src_col': 2, 'value': np.nan, 'value_text': 'note'}])
    assert value_mismatches(values, raw) == 0
    values.loc[0, 'value'] = 11.
    assert value_mismatches(values, raw) == 1
    values.loc[0, 'src_row'] = 3
    assert value_mismatches(values, raw) == 2


def test_invalid_build_keeps_previous_store(tmp_path, monkeypatch):
    out = tmp_path / 'processed'
    out.mkdir()
    (out / 'tables.parquet').write_bytes(b'prior')
    def fail(raw, staging, concordance, verbose, run_checks):
        staging.mkdir()
        (staging / 'tables.parquet').write_bytes(b'incomplete')
        raise ValueError('validation failed')
    monkeypatch.setattr(pipeline, '_build', fail)
    with pytest.raises(ValueError, match='validation failed'):
        pipeline.build(out_dir=out)
    assert (out / 'tables.parquet').read_bytes() == b'prior'


def test_successful_build_replaces_store(tmp_path, monkeypatch):
    out = tmp_path / 'processed'
    out.mkdir()
    (out / 'README.md').write_text('notes')
    (out / 'tables.parquet').write_bytes(b'prior')
    def succeed(raw, staging, concordance, verbose, run_checks):
        staging.mkdir()
        (staging / 'tables.parquet').write_bytes(b'new')
    monkeypatch.setattr(pipeline, '_build', succeed)
    assert pipeline.build(out_dir=out) == out
    assert (out / 'tables.parquet').read_bytes() == b'new'
    assert (out / 'README.md').read_text() == 'notes'


def test_global_warnings_are_included():
    db = object.__new__(Database)
    db._cache = {'tables': pd.DataFrame([{'table_id': 't', 'year': 2018}]),
                 'issues': pd.DataFrame([{'issue_id': 'global', 'handling': '', 'table_id': '', 'year': 0, 'severity': 'medium', 'title': 'global'},
                                         {'issue_id': 'other', 'handling': '', 'table_id': '', 'year': 1994, 'severity': 'high', 'title': 'other year'}])}
    assert db.warnings_for('t') == ['[medium] global']


def test_incomplete_panel_is_missing():
    ts = object.__new__(TimeSeries)
    ts.years = [1990, 2018]
    ts.groups = pd.DataFrame({'group_id': ['a'], 'label': ['A']})
    incomplete = _table()
    incomplete.meta['output_missing'] = True
    ts.transactions = lambda y: incomplete if y == 1990 else _table()
    panel = ts.panel('total_output')
    assert np.isnan(panel.loc['a', 1990])
    assert panel.loc['a', 2018] == 5.


def test_concordance_counts_from_editable_csv():
    # This verifies graph arithmetic independently of the Parquet store, not whether
    # sector assignments are economically correct. Sector positions are derived from codes.
    u = pd.read_csv(config.concordance_dir() / 'units.csv', dtype=str, keep_default_na=False)
    rows = []
    for y in YEARS:
        codes = sorted(u[f'code_{y}'].unique(), key=int)
        rows.extend({'year': y, 'level': FINEST[y], 'position': i, 'code': code, 'name': code}
                    for i, code in enumerate(codes, 1))
    c = Concordance(u, pd.DataFrame(rows))
    assert not c.validate()
    assert c.count([1994, 2000, 2006, 2018], 'strict') == 166
    assert c.count([1994, 2000, 2006, 2018], 'tolerant') == 177
    assert c.count([1994, 2000, 2006, 2018, 2018]) == 166
    with pytest.raises(ValueError):
        c.count([2018], 'typo')
    with pytest.raises(ValueError):
        c.groups([])
    invalid = Concordance(pd.concat([u, u.iloc[[0]]], ignore_index=True), pd.DataFrame(rows))
    assert invalid.validate()
    with pytest.raises(ValueError):
        invalid.groups([2018])


def test_long_layout_retains_text_only_cells():
    t = _table()
    t.data.loc['a', 'a'] = np.nan
    t.text = pd.DataFrame([{'row_key': 'a', 'col_key': 'a', 'text': 'not numeric'}])
    row = t.long().query("row_key == 'a' and col_key == 'a'").iloc[0]
    assert pd.isna(row.value) and row.value_text == 'not numeric'
