"""MCP server: lets an AI assistant query the store through the Model Context Protocol.

Run it with ``io-ph --missing zero serve-mcp`` (standard input/output transport, the usual choice for
desktop assistants) or ``io-ph --missing zero serve-mcp --transport streamable-http``.

Example client configuration (for clients that read a JSON list of servers)::

    {"mcpServers": {"io-ph": {"command": "io-ph", "args": ["--missing", "zero", "serve-mcp"]}}}

Design choices
--------------
* Tools return CSV text for tables, because a 240 x 240 matrix is far smaller as CSV than
  as JSON, and language models read CSV well. ``rows`` / ``cols`` filters and a
  ``max_cells`` limit keep answers to a size a model can use; when a request is too large
  the tool says so and suggests a filter instead of returning a truncated table.
* Descriptions of the tools state what each table means, because the assistant sees only
  those descriptions.
* The module works with version 2 of the ``mcp`` package (``MCPServer``) and falls back to
  version 1 (``FastMCP``).
"""
from __future__ import annotations

import pandas as pd

from .export import _clean
from .store import Database

INSTRUCTIONS = (
    "io-ph serves the Philippine input-output tables published by the PSA for 1990, 1994, 2000, 2006, 2012 and 2018, "
    "the 2018 supply and use tables, and time series stitched across years with a concordance. Start with "
    "store_summary or list_tables. Values are in the unit of each table (thousand pesos up to 2000, million pesos "
    "from 2006); time series are in million pesos. Check list_issues before interpreting 1990 or detailed 2018 values."
)


def instructions(missing: str) -> str:
    """Server instructions, with the missing-value setting the server was started with.

    The assistant cannot see how the server was started, so the instructions say it: with
    ``missing="zero"`` published blanks and single dashes are read as 0; with the default
    ``"preserve"`` they stay missing, and tools that need complete inputs refuse to compute.
    """
    if missing == "zero":
        policy = ('This server was started with missing="zero": published blanks and single dashes are read as 0 '
                  "in numerical results.")
    else:
        policy = ('This server was started with missing="preserve" (the default): published blanks and single dashes '
                  "stay missing, so tools that need complete inputs (supply and use transformations, time series, "
                  "some inverses) refuse to compute when their inputs contain such cells. The server must be restarted "
                  "with `io-ph --missing zero serve-mcp` to read them as 0.")
    return f"{INSTRUCTIONS} {policy} Excel errors and other text are never read as 0."


def _server_class():
    try:
        from mcp.server import MCPServer  # mcp >= 2
        return MCPServer
    except ImportError:  # pragma: no cover - mcp 1.x
        from mcp.server.fastmcp import FastMCP
        return FastMCP


def _filter(t, rows, cols):
    """Keep rows / columns whose key, code or label contains one of the given strings."""
    def pick(items, wanted):
        if not wanted:
            return items["key"].tolist()
        w = [s.lower() for s in wanted]
        m = items.apply(lambda r: any(x in str(r["key"]).lower() or x == str(r["code"]).lower()
                                      or x in str(r["label"]).lower() for x in w), axis=1)
        return items.loc[m, "key"].tolist()
    return t.data.loc[pick(t.rows, rows), pick(t.cols, cols)]


def _table_csv(t, rows, cols, max_cells) -> str:
    d = _filter(t, rows, cols)
    if d.size > max_cells:
        return (f"The selection has {d.shape[0]} rows x {d.shape[1]} columns = {d.size} cells, above max_cells={max_cells}. "
                f"Pass rows=[...] and/or cols=[...] (codes or parts of names), or raise max_cells.")
    labels_r = t.rows.set_index("key").label
    labels_c = t.cols.set_index("key").label
    d = d.copy()
    d.index = [f"{k} | {labels_r.get(k, '')}" for k in d.index]
    d.columns = [f"{k} | {labels_c.get(k, '')}" for k in d.columns]
    head = f"# {t.meta.get('table_id')} | unit: {t.meta.get('unit')} | source: {t.meta.get('source')}\n"
    warn = "".join(f"# warning: {w}\n" for w in t.meta.get("warnings", []) or [])
    return head + warn + d.to_csv()


def create_server(store: str | None = None, *, missing: str = "preserve"):
    """Create the MCP server with its tools."""
    db = Database(store, missing=missing)
    server = _server_class()("io-ph", instructions=instructions(missing))

    @server.tool()
    def store_summary() -> dict:
        """Counts that describe the store: years, tables, values, raw cells, checks."""
        return db.summary()

    @server.tool()
    def list_tables(year: int | None = None, kind: str | None = None) -> list[dict]:
        """Published tables. kind is one of transactions, transactions_domestic, imports_matrix, make,
        use_commodity_by_industry, coefficients, coefficients_commodity_by_industry, inverse, supply, use."""
        t = db.tables
        if year:
            t = t[t.year == year]
        if kind:
            t = t[t.kind == kind]
        cols = ["table_id", "year", "level", "kind", "row_axis", "col_axis", "unit", "notes"]
        return [_clean(r) for r in t[cols].to_dict("records")]

    @server.tool()
    def list_sectors(year: int, level: int | None = None, search: str | None = None) -> list[dict]:
        """Sectors of a published list (default: the most detailed list of the year)."""
        s = db.sector_list(year, level)
        if search:
            s = s[s.name.str.contains(search, case=False) | s.activity_name.str.contains(search, case=False)]
        return [_clean(r) for r in s.to_dict("records")]

    @server.tool()
    def get_table(year: int, kind: str = "transactions", level: int | None = None, source: str = "computed",
                  rows: list[str] | None = None, cols: list[str] | None = None, max_cells: int = 20000) -> str:
        """One table of one year as CSV. kind: transactions, domestic, imports, coefficients, inverse, make,
        use-by-industry, supply, use, sut-io (model D). source: computed (from the transaction table) or
        published (coefficients and inverse). rows/cols: codes or parts of names to keep."""
        if kind == "transactions":
            t = db.transactions(year, level)
        elif kind in ("domestic", "imports"):
            t = db.transactions(year, level, kind)
        elif kind == "coefficients":
            t = db.coefficients(year, level, source)
        elif kind == "inverse":
            t = db.inverse(year, level, source)
        elif kind == "make":
            t = db.table(year, "make", level)
        elif kind == "use-by-industry":
            t = db.table(year, "use_commodity_by_industry", level)
        elif kind in ("supply", "use"):
            t = db.table(year, kind, level)
        elif kind == "sut-io":
            t = db.sut(year).to_io("D")
        else:
            return f"unknown kind '{kind}'"
        return _table_csv(t, rows, cols, max_cells)

    @server.tool()
    def list_combinations(includes_2012: bool | None = None, min_years: int = 2) -> list[dict]:
        """How many consistent sectors each combination of years allows (strict and tolerant rules)."""
        c = db.combinations()
        if includes_2012 is not None:
            c = c[c.includes_2012 == includes_2012]
        return [_clean(r) for r in c[c.n_years >= min_years].to_dict("records")]

    @server.tool()
    def series_groups(years: list[int], rule: str = "strict") -> list[dict]:
        """Groups that make the given years consistent, with the sector codes of each year in each group."""
        return [_clean(r) for r in db.concordance.groups(years, rule).groups.to_dict("records")]

    @server.tool()
    def series_table(years: list[int], year: int, kind: str = "transactions", rule: str = "strict",
                     rows: list[str] | None = None, cols: list[str] | None = None, max_cells: int = 20000) -> str:
        """One year of a stitched time series as CSV (million pesos). kind: transactions, coefficients, inverse."""
        ts = db.series(years, rule)
        t = {"transactions": ts.transactions, "coefficients": ts.coefficients, "inverse": ts.inverse}[kind](year)
        return _table_csv(t, rows, cols, max_cells)

    @server.tool()
    def series_panel(years: list[int], measure: str = "total_output", rule: str = "strict") -> str:
        """One measure for every group (rows) and year (columns), as CSV. measure: total_output, value_added_total,
        compensation, gos, net_taxes, household_consumption, government_consumption, gfcf, inventories_valuables,
        exports, imports, intermediate_demand_total, final_demand_gross."""
        return db.series(years, rule).panel(measure).to_csv()

    @server.tool()
    def list_issues(year: int | None = None) -> list[dict]:
        """Known problems in the published data, with how io-ph handles them."""
        i = db.issues
        if year:
            i = i[(i.year == year) | (i.year == 0)]
        return [_clean(r) for r in i.to_dict("records")]

    @server.tool()
    def find_concordance_units(text: str) -> list[dict]:
        """Concordance units whose label or sector names contain the text, with their sector code in each year."""
        u = db.units
        names = [c for c in u.columns if c.startswith("name_") or c == "unit_label"]
        m = u[names].apply(lambda col: col.str.contains(text, case=False)).any(axis=1)
        keep = ["unit_id", "unit_label", "minor", "notes"] + [c for c in u.columns if c.startswith("code_")]
        return [_clean(r) for r in u.loc[m, keep].to_dict("records")]

    return server
