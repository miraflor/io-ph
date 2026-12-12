"""REST API over the store (FastAPI).

Run it with ``io-ph --missing zero serve-api`` and open ``http://127.0.0.1:8000/docs`` for the interactive
documentation that FastAPI generates from the signatures below.

Every endpoint that returns a table accepts ``format=json`` (default) or ``format=csv``.
JSON tables have the shape ``{"meta": ..., "rows": [...], "cols": [...], "data": [[...]]}``
(see :func:`io_ph.export.table_to_dict`); data frames are returned as a list of records.

The endpoints mirror the CLI:

=============================  ====================================================
``GET /``                      store summary and a list of endpoints
``GET /tables``                table register (filters: year, kind)
``GET /sectors/{year}``        sector list (level, search)
``GET /years/{year}/{kind}``   one table of one year (level, source, model, layout)
``GET /raw``                   raw cells (table_id, file, role, limit, offset)
``GET /combinations``          group counts for every combination of years
``GET /frontier``              most detailed combination for each series length
``GET /series/groups``         groups of a combination (years, rule, mapping)
``GET /series/table``          one year of a stitched series (years, year, kind, rule)
``GET /series/panel``          one measure by group and year (years, measure, rule)
``GET /issues``                known data problems
``GET /checks``                build checks
``GET /concordance/find``      concordance units matching a text
=============================  ====================================================
"""
from __future__ import annotations

import json

import pandas as pd

from .export import _clean, table_to_csv_text, table_to_dict
from .store import Database


def create_app(store: str | None = None, *, missing: str = "preserve"):
    """Create the FastAPI application bound to one store."""
    from fastapi import FastAPI, HTTPException, Query
    from fastapi.responses import JSONResponse, PlainTextResponse

    db = Database(store, missing=missing)
    app = FastAPI(title="io-ph", version="0.1.0",
                  description="Philippine input-output and supply-use tables (PSA): year tables, coefficients, "
                              "Leontief inverses, supply and use transformations, and stitched time series.")

    def frame(df: pd.DataFrame, fmt: str):
        if fmt == "csv":
            return PlainTextResponse(df.to_csv(index=False), media_type="text/csv")
        return JSONResponse([_clean(r) for r in df.to_dict("records")])

    def table(t, fmt: str, layout: str):
        if fmt == "csv":
            return PlainTextResponse(table_to_csv_text(t, layout), media_type="text/csv")
        if layout == "long":
            return JSONResponse([_clean(r) for r in t.long().to_dict("records")])
        return JSONResponse(table_to_dict(t))

    def guard(fn):
        """Turn lookup errors into HTTP errors with a readable message."""
        try:
            return fn()
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc).strip('"'))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    def years_of(s: str) -> list[int]:
        return [int(x) for x in s.replace(" ", ",").split(",") if x.strip()]

    @app.get("/")
    def root():
        """Store summary and the list of endpoints."""
        return {**db.summary(), "endpoints": [r.path for r in app.routes if hasattr(r, "methods")]}

    @app.get("/tables")
    def tables(year: int | None = None, kind: str | None = None, format: str = "json"):
        """The table register."""
        t = db.tables
        if year:
            t = t[t.year == year]
        if kind:
            t = t[t.kind == kind]
        return frame(t, format)

    @app.get("/sectors/{year}")
    def sectors(year: int, level: int | None = None, search: str | None = None, format: str = "json"):
        """Sectors of a published list."""
        def go():
            s = db.sector_list(year, level)
            if search:
                s = s[s.name.str.contains(search, case=False) | s.activity_name.str.contains(search, case=False)]
            return frame(s, format)
        return guard(go)

    @app.get("/years/{year}/{kind}")
    def year_table(year: int, kind: str, level: int | None = None,
                   source: str = Query("computed", pattern="^(computed|published)$"),
                   model: str = Query("D", pattern="^[ABCD]$"), million: bool = False,
                   layout: str = Query("wide", pattern="^(wide|long)$"), format: str = "json"):
        """One table of one year. ``kind``: transactions, domestic, imports, coefficients,
        inverse, make, use-by-industry, supply, use, sut-io."""
        def go():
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
                t = db.sut(year).to_io(model)
            else:
                raise KeyError(f"unknown kind '{kind}'")
            return table(t.in_million() if million else t, format, layout)
        return guard(go)

    @app.get("/raw")
    def raw(table_id: str | None = None, file: str | None = None, role: str | None = None,
            limit: int = 10000, offset: int = 0, format: str = "json"):
        """Raw cells exactly as stored in the source files (paged with limit and offset)."""
        return guard(lambda: frame(db.raw_cells(table_id=table_id, file=file, role=role).iloc[offset:offset + limit], format))

    @app.get("/combinations")
    def combinations(includes_2012: bool | None = None, includes_1990: bool | None = None, min_years: int = 2,
                     format: str = "json"):
        """Consistent sectors for every combination of years."""
        c = db.combinations()
        if includes_2012 is not None:
            c = c[c.includes_2012 == includes_2012]
        if includes_1990 is not None:
            c = c[c.includes_1990 == includes_1990]
        return frame(c[c.n_years >= min_years], format)

    @app.get("/frontier")
    def frontier(rule: str = Query("strict", pattern="^(strict|tolerant)$"), format: str = "json"):
        """The most detailed combination for each series length, with and without 2012."""
        c, col, rows = db.combinations(), f"groups_{rule}", []
        for k in sorted(c.n_years.unique()):
            for has in (False, True):
                d = c[(c.n_years == k) & (c.includes_2012 == has)]
                if len(d):
                    b = d.sort_values([col, "span_years"], ascending=[False, False]).iloc[0]
                    rows.append({"years_in_series": int(k), "includes_2012": has, "combination": b.combination,
                                 "span_years": int(b.span_years), "groups": int(b[col])})
        return frame(pd.DataFrame(rows), format)

    @app.get("/series/groups")
    def series_groups(years: str, rule: str = Query("strict", pattern="^(strict|tolerant)$"), mapping: bool = False,
                      format: str = "json"):
        """Groups of a combination of years (``years=1994,2000,2006,2018``)."""
        def go():
            g = db.concordance.groups(years_of(years), rule)
            return frame(g.mapping if mapping else g.groups, format)
        return guard(go)

    @app.get("/series/table")
    def series_table(years: str, year: int, kind: str = Query("transactions", pattern="^(transactions|coefficients|inverse)$"),
                     rule: str = Query("strict", pattern="^(strict|tolerant)$"),
                     layout: str = Query("wide", pattern="^(wide|long)$"), format: str = "json"):
        """One year of a stitched time series."""
        def go():
            ts = db.series(years_of(years), rule)
            t = {"transactions": ts.transactions, "coefficients": ts.coefficients, "inverse": ts.inverse}[kind](year)
            return table(t, format, layout)
        return guard(go)

    @app.get("/series/panel")
    def series_panel(years: str, measure: str = "total_output",
                     rule: str = Query("strict", pattern="^(strict|tolerant)$"), format: str = "json"):
        """One measure for every group and year."""
        return guard(lambda: frame(db.series(years_of(years), rule).panel(measure).reset_index(), format))

    @app.get("/issues")
    def issues(year: int | None = None, severity: str | None = None, format: str = "json"):
        """Known problems in the published data."""
        i = db.issues
        if year:
            i = i[(i.year == year) | (i.year == 0)]
        if severity:
            i = i[i.severity == severity]
        return frame(i, format)

    @app.get("/checks")
    def checks(failed: bool = False, format: str = "json"):
        """Checks run by the build."""
        c = db.checks
        return frame(c[~c.passed] if failed else c, format)

    @app.get("/concordance/find")
    def concordance_find(text: str, format: str = "json"):
        """Concordance units whose label or sector names contain ``text``."""
        u = db.units
        names = [c for c in u.columns if c.startswith("name_") or c == "unit_label"]
        m = u[names].apply(lambda col: col.str.contains(text, case=False)).any(axis=1)
        return frame(u[m], format)

    return app
