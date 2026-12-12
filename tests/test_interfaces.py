"""Tests of the CLI, the exports, the REST API and the MCP server."""
import asyncio
import io
import json

import pandas as pd
import pytest
from click.testing import CliRunner

from io_ph.cli import main
from io_ph.export import write_table


def test_cli_info(db):
    r = CliRunner().invoke(main, ["info"])
    assert r.exit_code == 0 and "tables" in r.output


def test_cli_get_prints_csv(db):
    r = CliRunner().invoke(main, ["get", "2018", "transactions", "--level", "16"])
    assert r.exit_code == 0
    df = pd.read_csv(io.StringIO(r.stdout), header=[0, 1], index_col=[0, 1])
    assert df.shape[0] >= 16


def test_cli_series_writes_folder(db, tmp_path):
    r = CliRunner().invoke(main, ["--missing", "zero", "series", "2012,2018", "-o", str(tmp_path / "s")])
    assert r.exit_code == 0
    assert (tmp_path / "s" / "transactions_2012.csv").exists()
    meta = json.loads((tmp_path / "s" / "series.json").read_text())
    assert meta["groups"] == 61


@pytest.mark.parametrize("fmt", ["csv", "json", "parquet", "xlsx"])
def test_export_formats(db, tmp_path, fmt):
    t = db.transactions(2018, 16)
    p = write_table(t, tmp_path / f"t.{fmt}")
    assert p.exists() and p.stat().st_size > 0
    if fmt == "csv":
        back = pd.read_csv(p, header=[0, 1], index_col=[0, 1])
        assert back.shape == t.data.shape


def test_api(db):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from io_ph.api import create_app
    c = TestClient(create_app(missing="zero"))
    assert c.get("/").status_code == 200
    assert len(c.get("/tables", params={"year": 2018}).json()) == 11
    r = c.get("/years/2018/transactions", params={"level": 16, "format": "csv"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    j = c.get("/years/2018/inverse", params={"level": 16}).json()
    assert len(j["data"]) == 16
    assert c.get("/series/panel", params={"years": "2012,2018"}).status_code == 200
    assert c.get("/years/2012/inverse", params={"source": "published"}).status_code == 404


def test_mcp_server(db):
    pytest.importorskip("mcp")
    from io_ph.mcp_server import create_server
    s = create_server()

    async def go():
        tools = {t.name for t in await s.list_tools()}
        assert {"get_table", "series_table", "list_combinations"} <= tools
        r = await s.call_tool("get_table", {"year": 2018, "kind": "transactions", "level": 16})
        return r

    r = asyncio.run(go())
    text = r.content[0].text if hasattr(r, "content") else r[0].text
    assert "2018_16_transactions" in text


@pytest.mark.parametrize("getter", ["published", "computed_inverse", "harmonized", "derived"])
def test_long_layout_for_every_source(db, getter):
    """Every kind of table (published, computed, harmonized, derived) can be written in long layout."""
    if getter == "published":
        t = db.transactions(2018, 16)
    elif getter == "computed_inverse":
        t = db.inverse(2018, 16)
    elif getter == "harmonized":
        t = db.series([2012, 2018]).inverse(2012)
    else:
        t = db.sut(2018).to_io("B")
    lg = t.long()
    assert {"row_key", "col_key", "value", "row_label", "col_label"} <= set(lg.columns)
    assert len(lg) > 0
