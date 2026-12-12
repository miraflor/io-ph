"""Command line interface: ``io-ph <command> ...``.

Every command reads the parquet store (``data/processed``) except ``build``, which writes it.
Tables are printed as CSV on standard output unless ``-o/--output`` names a file; the format
follows ``-f/--format`` or the file extension.

Examples
--------
::

    io-ph build                                   # read data/raw/psa, write data/processed
    io-ph info                                    # what is in the store
    io-ph tables --year 2018                      # published tables of 2018
    io-ph get 2018 transactions -o tt2018.xlsx    # one table, Excel
    io-ph get 2006 inverse --source published     # as PSA printed it
    io-ph --missing zero get 2018 sut-io --model D -o d.csv      # supply and use -> model D
    io-ph frontier                                # longest and most detailed series
    io-ph groups 1994,2000,2006,2018 --rule tolerant
    io-ph --missing zero series 1994,2000,2006,2018 --rule tolerant -o out/series   # everything, one folder
    io-ph --missing zero panel 1994,2000,2006,2018 total_output  # one measure, groups by years
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import click
import pandas as pd

from .export import FORMATS, write_frame, write_table


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _db(ctx):
    """Open the store once per command (path from --store or the default location)."""
    from .store import Database
    if ctx.obj.get("db") is None:
        ctx.obj["db"] = Database(ctx.obj.get("store"), missing=ctx.obj["missing"])
    return ctx.obj["db"]


def _years(s: str) -> list[int]:
    """Parse "1994,2000,2006" (or "1994 2000") into a list of years."""
    return [int(x) for x in s.replace(" ", ",").split(",") if x.strip()]


def _emit_frame(df: pd.DataFrame, output: str | None, fmt: str | None):
    """Write a data frame to a file, or print it as CSV / JSON."""
    if output:
        p = write_frame(df, output, fmt)
        click.echo(f"wrote {p}", err=True)
    elif (fmt or "csv") == "json":
        click.echo(df.to_json(orient="records", indent=1))
    else:
        click.echo(df.to_csv(index=False), nl=False)


def _emit_table(t, output: str | None, fmt: str | None, layout: str):
    """Write a Table to a file, or print it (CSV or JSON) on standard output."""
    from .export import table_to_csv_text, table_to_dict
    if output:
        p = write_table(t, output, fmt, layout)
        click.echo(f"wrote {p}", err=True)
    elif (fmt or "csv") == "json":
        click.echo(json.dumps(table_to_dict(t)))
    else:
        click.echo(table_to_csv_text(t, layout), nl=False)
    for w in t.meta.get("warnings", []) or []:
        click.echo(f"warning: {w}", err=True)


fmt_opt = click.option("-f", "--format", "fmt", type=click.Choice(FORMATS), default=None,
                       help="Output format (default: from the file extension, or csv).")
out_opt = click.option("-o", "--output", type=click.Path(dir_okay=False), default=None,
                       help="Output file (default: print to standard output).")
layout_opt = click.option("--layout", type=click.Choice(["wide", "long"]), default="wide", show_default=True,
                          help="wide = as printed; long = one record per cell.")
rule_opt = click.option("--rule", type=click.Choice(["strict", "tolerant"]), default="strict", show_default=True,
                        help="strict: exact sums of whole sectors; tolerant: small moved activities stay in their old sector.")


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.option("--store", type=click.Path(file_okay=False), default=None, envvar="IO_PH_STORE",
              help="Folder of the parquet store (default: data/processed).")
@click.option("--missing", type=click.Choice(["preserve", "zero"]), default="preserve", show_default=True,
              help="Numeric policy: zero assumes published blanks/dashes are structural zeros; errors stay missing.")
@click.version_option(package_name="io-ph")
@click.pass_context
def main(ctx, store, missing):
    """io-ph: Philippine input-output and supply-use tables (PSA).

    Build the store once with `io-ph build`, then query years, tables and time series.
    """
    ctx.ensure_object(dict)
    ctx.obj["store"] = store
    ctx.obj["missing"] = missing


# ---------------------------------------------------------------------------
# build and inspect
# ---------------------------------------------------------------------------
@main.command()
@click.option("--raw", type=click.Path(file_okay=False), default=None, help="Folder with the PSA files (default: data/raw/psa).")
@click.option("--out", type=click.Path(file_okay=False), default=None, help="Output folder (default: data/processed).")
@click.option("--concordance", type=click.Path(file_okay=False), default=None, help="Folder with units.csv and vocabulary.csv.")
@click.option("--no-checks", is_flag=True, help="Skip the checks at the end of the build.")
@click.option("-q", "--quiet", is_flag=True, help="Print nothing.")
def build(raw, out, concordance, no_checks, quiet):
    """Read the PSA source files and write the parquet store."""
    from .build import build as run
    run(raw, out, concordance, verbose=not quiet, run_checks=not no_checks)


@main.command()
@click.pass_context
def info(ctx):
    """Summary of the store: years, tables, cells, checks."""
    s = _db(ctx).summary()
    for k, v in s.items():
        click.echo(f"{k:>18}: {v}")


@main.command()
@click.option("--year", type=int, default=None)
@click.option("--kind", default=None, help="transactions, coefficients, inverse, supply, use, make, ...")
@fmt_opt
@out_opt
@click.pass_context
def tables(ctx, year, kind, fmt, output):
    """List the published tables (the table register)."""
    t = _db(ctx).tables
    if year:
        t = t[t.year == year]
    if kind:
        t = t[t.kind == kind]
    cols = ["table_id", "year", "level", "kind", "row_axis", "col_axis", "unit", "n_values", "n_residue_cells", "file"]
    _emit_frame(t[cols] if not output else t, output, fmt)


@main.command()
@click.argument("year", type=int)
@click.option("--level", type=int, default=None, help="Sector list level (default: the most detailed).")
@click.option("--search", default=None, help="Keep sectors whose name contains this text (case ignored).")
@fmt_opt
@out_opt
@click.pass_context
def sectors(ctx, year, level, search, fmt, output):
    """Sectors of a published list, with parents, activity names and PSIC codes."""
    s = _db(ctx).sector_list(year, level)
    if search:
        s = s[s.name.str.contains(search, case=False) | s.activity_name.str.contains(search, case=False)]
    _emit_frame(s, output, fmt)


# ---------------------------------------------------------------------------
# year tables
# ---------------------------------------------------------------------------
GET_KINDS = ["transactions", "domestic", "imports", "coefficients", "inverse", "make", "use-by-industry",
             "supply", "use", "sut-io"]


@main.command()
@click.argument("year", type=int)
@click.argument("kind", type=click.Choice(GET_KINDS))
@click.option("--level", type=int, default=None, help="Published level (default: the most detailed).")
@click.option("--source", type=click.Choice(["computed", "published"]), default="computed", show_default=True,
              help="For coefficients and inverse: computed from the transaction table, or as published.")
@click.option("--model", type=click.Choice(["A", "B", "C", "D"]), default="D", show_default=True,
              help="For sut-io: Eurostat transformation model.")
@click.option("--million", is_flag=True, help="Convert flows to million pesos.")
@layout_opt
@fmt_opt
@out_opt
@click.pass_context
def get(ctx, year, kind, level, source, model, million, layout, fmt, output):
    """One table of one year.

    \b
    KIND is one of:
      transactions      transaction table (total flows)
      domestic          domestic flows (1990, 1994)
      imports           import matrix (1990, 1994)
      coefficients      technical coefficients (--source computed|published)
      inverse           Leontief inverse (--source computed|published)
      make              make matrix (1990, 1994 at 59)
      use-by-industry   commodity x industry use matrix (1994 at 59)
      supply, use       supply and use tables (2018)
      sut-io            supply and use -> symmetric table (--model A|B|C|D; 2018, 1994)
    """
    db = _db(ctx)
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
    else:
        t = db.sut(year).to_io(model)
    if million:
        t = t.in_million()
    _emit_table(t, output, fmt, layout)


@main.command()
@click.option("--table", "table_id", default=None, help="Table id, for example 2018_240_transactions.")
@click.option("--file", "file", default=None, help="Source file relative to data/raw/psa.")
@click.option("--role", default=None, help="value, row_item, col_item, title, corner, separator, residue, classification, ...")
@fmt_opt
@out_opt
@click.pass_context
def raw(ctx, table_id, file, role, fmt, output):
    """Raw cells exactly as in the source files (row and column numbers as in Excel)."""
    _emit_frame(_db(ctx).raw_cells(table_id=table_id, file=file, role=role), output, fmt)


# ---------------------------------------------------------------------------
# concordance and time series
# ---------------------------------------------------------------------------
@main.command()
@click.option("--with-2012/--without-2012", default=None, help="Keep only combinations with / without 2012.")
@click.option("--with-1990/--without-1990", default=None, help="Keep only combinations with / without 1990.")
@click.option("--min-years", type=int, default=2, show_default=True)
@fmt_opt
@out_opt
@click.pass_context
def combos(ctx, with_2012, with_1990, min_years, fmt, output):
    """Consistent sectors for every combination of years (strict and tolerant)."""
    c = _db(ctx).combinations()
    if with_2012 is not None:
        c = c[c.includes_2012 == with_2012]
    if with_1990 is not None:
        c = c[c.includes_1990 == with_1990]
    _emit_frame(c[c.n_years >= min_years], output, fmt)


@main.command()
@rule_opt
@click.pass_context
def frontier(ctx, rule):
    """The most detailed combination for each series length, with and without 2012."""
    c = _db(ctx).combinations()
    col = f"groups_{rule}"
    rows = []
    for k in sorted(c.n_years.unique()):
        for has in (False, True):
            d = c[(c.n_years == k) & (c.includes_2012 == has)]
            if len(d):
                b = d.sort_values([col, "span_years"], ascending=[False, False]).iloc[0]
                rows.append({"years_in_series": k, "includes_2012": has, "combination": b.combination,
                             "span_years": b.span_years, "groups": b[col]})
    click.echo(pd.DataFrame(rows).to_string(index=False))


@main.command()
@click.argument("years")
@rule_opt
@click.option("--mapping", is_flag=True, help="Print the sector-to-group mapping instead of the group list.")
@fmt_opt
@out_opt
@click.pass_context
def groups(ctx, years, rule, mapping, fmt, output):
    """Groups of a combination of years, e.g. `io-ph groups 1994,2000,2006,2018`."""
    g = _db(ctx).concordance.groups(_years(years), rule)
    _emit_frame(g.mapping if mapping else g.groups, output, fmt)


@main.command()
@click.argument("years")
@rule_opt
@click.option("--kinds", default="transactions,coefficients,inverse", show_default=True,
              help="Comma-separated kinds to write for every year.")
@click.option("-f", "--format", "fmt", type=click.Choice(FORMATS), default="csv", show_default=True)
@click.option("-o", "--output", type=click.Path(file_okay=False), required=True, help="Output folder.")
@click.pass_context
def series(ctx, years, rule, kinds, fmt, output):
    """Stitch a time series and write all of it to a folder."""
    ts = _db(ctx).series(_years(years), rule)
    paths = ts.export(output, fmt, tuple(k.strip() for k in kinds.split(",")))
    click.echo(f"{len(ts.groups)} groups; wrote {len(paths)} files to {output}", err=True)
    for y, ws in ts.warnings().items():
        for w in ws:
            click.echo(f"warning {y}: {w}", err=True)


@main.command("series-table")
@click.argument("years")
@click.argument("year", type=int)
@click.argument("kind", type=click.Choice(["transactions", "coefficients", "inverse"]))
@rule_opt
@layout_opt
@fmt_opt
@out_opt
@click.pass_context
def series_table(ctx, years, year, kind, rule, layout, fmt, output):
    """One year of a stitched series, e.g. `io-ph --missing zero series-table 1994,2006,2018 2006 inverse`."""
    ts = _db(ctx).series(_years(years), rule)
    t = {"transactions": ts.transactions, "coefficients": ts.coefficients, "inverse": ts.inverse}[kind](year)
    _emit_table(t, output, fmt, layout)


@main.command()
@click.argument("years")
@click.argument("measure")
@rule_opt
@fmt_opt
@out_opt
@click.pass_context
def panel(ctx, years, measure, rule, fmt, output):
    """One measure for every group and year (total_output, value_added_total, exports, ...)."""
    p = _db(ctx).series(_years(years), rule).panel(measure).reset_index()
    _emit_frame(p, output, fmt)


# ---------------------------------------------------------------------------
# quality
# ---------------------------------------------------------------------------
@main.command()
@click.option("--failed", is_flag=True, help="Show only failed checks.")
@click.pass_context
def checks(ctx, failed):
    """Checks run by the build (identities, published vs computed, aggregation, losslessness)."""
    c = _db(ctx).checks
    if failed:
        c = c[~c.passed]
    with pd.option_context("display.max_colwidth", 60, "display.width", 200):
        click.echo(c[["check_id", "value", "threshold", "passed", "explained_by_issue"]].to_string(index=False))


@main.command()
@click.option("--year", type=int, default=None)
@click.option("--severity", type=click.Choice(["high", "medium", "low", "info"]), default=None)
@click.option("--full", is_flag=True, help="Show descriptions and handling.")
@click.pass_context
def issues(ctx, year, severity, full):
    """Known problems in the published data."""
    i = _db(ctx).issues
    if year:
        i = i[(i.year == year) | (i.year == 0)]
    if severity:
        i = i[i.severity == severity]
    for r in i.itertuples():
        click.echo(f"[{r.severity}] {r.issue_id}: {r.title}")
        if full:
            click.echo(f"    {r.description}\n    handling: {r.handling}\n")


@main.group()
def concordance():
    """Inspect the cross-year concordance (concordance/units.csv)."""


@concordance.command("check")
@click.pass_context
def concordance_check(ctx):
    """Validate the concordance against the sector lists."""
    probs = _db(ctx).concordance.validate()
    click.echo("concordance is valid" if not probs else "\n".join(probs))
    sys.exit(1 if probs else 0)


@concordance.command("find")
@click.argument("text")
@click.pass_context
def concordance_find(ctx, text):
    """Find units whose label or sector names contain TEXT, with their sector in each year."""
    u = _db(ctx).units
    names = [c for c in u.columns if c.startswith("name_") or c == "unit_label"]
    m = u[names].apply(lambda col: col.str.contains(text, case=False)).any(axis=1)
    cols = ["unit_id", "unit_label", "minor"] + [f"code_{y}" for y in (1990, 1994, 2000, 2006, 2012, 2018)] + ["notes"]
    with pd.option_context("display.max_colwidth", 80, "display.width", 250):
        click.echo(u.loc[m, cols].to_string(index=False))


# ---------------------------------------------------------------------------
# servers
# ---------------------------------------------------------------------------
@main.command("serve-api")
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", type=int, default=8000, show_default=True)
@click.pass_context
def serve_api(ctx, host, port):
    """Run the REST API (needs the 'api' extra: pip install -e '.[api]')."""
    import uvicorn
    from .api import create_app
    uvicorn.run(create_app(ctx.obj.get("store"), missing=ctx.obj["missing"]), host=host, port=port)


@main.command("serve-mcp")
@click.option("--transport", type=click.Choice(["stdio", "streamable-http", "sse"]), default="stdio", show_default=True)
@click.pass_context
def serve_mcp(ctx, transport):
    """Run the MCP server (needs the 'mcp' extra: pip install -e '.[mcp]')."""
    from .mcp_server import create_server
    create_server(ctx.obj.get("store"), missing=ctx.obj["missing"]).run(transport=transport)


if __name__ == "__main__":  # pragma: no cover
    main()
