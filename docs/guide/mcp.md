# MCP server

io-ph includes a server for the Model Context Protocol (MCP), the protocol AI assistants use to call tools (`src/io_ph/mcp_server.py`). With it, an assistant can list the tables, read any table or time series, and check the known data issues.

## Running it

```bash
pip install -e '.[mcp]'
io-ph --missing zero serve-mcp                          # standard input/output (for desktop assistants)
io-ph --missing zero serve-mcp --transport streamable-http
```

The module works with version 2 of the `mcp` package (`MCPServer`) and falls back to version 1 (`FastMCP`).

## Client configuration

For clients that read a JSON list of servers:

```json
{
  "mcpServers": {
    "io-ph": {"command": "io-ph", "args": ["--missing", "zero", "serve-mcp"]}
  }
}
```

If the `io-ph` command is not on the client's path, give the full path of the Python executable and use `["-m", "io_ph.cli", "--missing", "zero", "serve-mcp"]` as arguments, with the repository as working folder.

## Tools

| Tool | What it returns |
| --- | --- |
| `store_summary` | years, tables, values, raw cells, checks |
| `list_tables(year, kind)` | the table register |
| `list_sectors(year, level, search)` | a sector list |
| `get_table(year, kind, level, source, rows, cols, max_cells)` | one table of one year, as CSV |
| `list_combinations(includes_2012, min_years)` | group counts for combinations of years |
| `series_groups(years, rule)` | groups of a combination, with sector codes per year |
| `series_table(years, year, kind, rule, rows, cols, max_cells)` | one year of a series, as CSV |
| `series_panel(years, measure, rule)` | one measure by group and year, as CSV |
| `list_issues(year)` | known data problems and how io-ph handles them |
| `find_concordance_units(text)` | concordance units with their sector in each year |

Tables are returned as CSV because a 240 by 240 matrix is much smaller as CSV than as JSON. The first lines of each answer give the table id, unit, source and warnings. `rows` and `cols` keep only items whose code equals, or whose key or name contains, one of the given strings; `max_cells` (default 20,000) stops answers that would be too large, and the tool then says how many cells the request has and suggests a filter.

## Example requests an assistant can serve

- "What did households spend on rice milling products in 2006?" calls `get_table(2006, "transactions", rows=["rice"], cols=["household"])`.
- "Compare the output multipliers of construction in 2006 and 2018 on a consistent basis" calls `series_table([2006, 2018], 2006, "inverse", rows=..., cols=[...])` for each year.
- "Which years can I compare at a detailed level?" calls `list_combinations(includes_2012=False)`.
