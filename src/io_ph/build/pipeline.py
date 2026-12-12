"""The build: PSA source files in, parquet store out.

Steps (each prints one line when ``verbose``):

1. list the source files with checksums                        -> files.parquet
2. interpret every table in ``specs.py``                         (parse.py)
3. copy every non-empty cell of every spreadsheet, and record
   how each cell of an interpreted sheet was used               -> raw_cells.parquet, merged_cells.parquet
4. registers of tables, items and values                        -> tables.parquet, items.parquet, values.parquet
5. vocabulary for non-sector items (concordance/vocabulary.csv,
   written on the first build, read afterwards)                 -> vocabulary.parquet
6. sector register with names, PSIC codes and parents           -> sectors.parquet
7. cross-year concordance (concordance/units.csv)                -> concordance_units.parquet
8. issue register                                               -> issues.parquet
9. group counts for every combination of years                  -> combinations.parquet
10. checks through the public API                               -> checks.parquet

The build never changes a raw file. Running it twice gives the same store.
"""
from __future__ import annotations

import time
import shutil
import tempfile
from pathlib import Path

import pandas as pd

from .. import config
from . import checks as checks_mod
from .issues import issue_register
from .parse import parse_table
from .raw import file_manifest, merged_ranges, raw_cells
from .registers import attach_vocabulary, item_register, sector_register, table_register
from .specs import CLASSIFICATION_FILES, NOT_INTERPRETED, SPECS
from .vocab import default_vocabulary


def _say(verbose, t0, msg):
    if verbose:
        print(f"[{time.time() - t0:6.1f}s] {msg}", flush=True)


def _write(df: pd.DataFrame, out: Path, name: str):
    """Write a data frame as parquet, turning mixed-type text columns into strings."""
    d = df.copy()
    for c in d.columns:
        if d[c].dtype == object:
            d[c] = d[c].where(d[c].isna(), d[c].astype(str))
    d.to_parquet(out / f"{name}.parquet", index=False)


def build(raw_root: str | Path | None = None, out_dir: str | Path | None = None,
          concordance_root: str | Path | None = None, verbose: bool = True, run_checks: bool = True) -> Path:
    """Build and validate in a staging directory before replacing the store."""
    out = Path(out_dir) if out_dir else config.processed_dir()
    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    # Use the same filesystem for renames. A failed build leaves the prior store intact.
    with tempfile.TemporaryDirectory(prefix=".io-ph-build-", dir=out.parent) as temp:
        staging = Path(temp) / "store"
        backup = Path(temp) / "previous"
        _build(raw_root, staging, concordance_root, verbose, run_checks)
        if out.exists():
            # Preserve non-generated files, e.g. data/processed/README.md.
            for p in out.iterdir():
                if not p.name.endswith(".parquet"):
                    if p.is_dir():
                        shutil.copytree(p, staging / p.name)
                    else:
                        shutil.copy2(p, staging / p.name)
            out.rename(backup)
        try:
            staging.rename(out)
        except BaseException:
            if backup.exists():
                backup.rename(out)
            raise
    return out


def _build(raw_root, out_dir, concordance_root, verbose, run_checks):
    """Write the store to a temporary location; never publish failed validation."""
    from importlib import import_module
    for dependency in ("openpyxl", "xlrd", "python_calamine"):
        try:
            import_module(dependency)
        except ImportError as exc:
            raise ImportError('Rebuilding requires the build extra: python -m pip install -e ".[build]"') from exc
    t0 = time.time()
    raw = Path(raw_root) if raw_root else config.raw_dir()
    out = Path(out_dir) if out_dir else config.processed_dir()
    conc = Path(concordance_root) if concordance_root else config.concordance_dir()
    out.mkdir(parents=True, exist_ok=True)

    # 1. files
    files = file_manifest(raw)
    _say(verbose, t0, f"{len(files)} source files listed")
    unknown = files.loc[files.use == "unknown", "file"].tolist()
    if unknown:
        raise ValueError(f"Unregistered source files: {unknown}")

    # 2. interpret every table
    cache, parsed = {}, {}
    for s in SPECS:
        parsed[s.table_id] = parse_table(s, raw, cache)
    _say(verbose, t0, f"{len(parsed)} tables interpreted")

    # 3. raw cells with their roles
    rc = raw_cells(raw)
    rc["table_id"] = ""
    rc["role"] = ""
    for tid, p in parsed.items():
        s = p.spec
        if isinstance(s.sheet, int):
            m = (rc.file == s.path) & (rc.sheet_index == s.sheet)
        else:
            m = (rc.file == s.path) & (rc.sheet_name == s.sheet)
        idx = rc.index[m]
        roles = p.cell_roles.set_index(["row", "col"]).role
        key = pd.MultiIndex.from_arrays([rc.loc[idx, "row"].values, rc.loc[idx, "col"].values])
        rc.loc[idx, "role"] = roles.reindex(key).fillna("").values
        rc.loc[idx, "table_id"] = tid
    interpreted_files = {s.path for s in SPECS}
    rc.loc[(rc.role == "") & rc.file.isin(CLASSIFICATION_FILES), "role"] = "classification"
    rc.loc[(rc.role == "") & rc.file.isin(NOT_INTERPRETED), "role"] = "not_interpreted"
    rc.loc[(rc.role == "") & rc.file.isin(interpreted_files) & (rc.table_id == ""), "role"] = "sheet_not_interpreted"
    unroled = int((rc.role == "").sum())
    _say(verbose, t0, f"{len(rc):,} raw cells; cells of interpreted sheets without a role: {unroled}")
    if unroled:
        raise ValueError(f"{unroled} raw cells have no recorded role")
    merged = merged_ranges(raw)
    if (merged.first_row == 0).any():
        raise ValueError("Could not read merged ranges: " + "; ".join(merged.loc[merged.first_row == 0, "file"]))

    # 4. registers and values
    tables = table_register(parsed)
    items = item_register(parsed)
    values = pd.concat([p.values.assign(table_id=tid) for tid, p in parsed.items()], ignore_index=True)
    values = values[["table_id", "row_pos", "col_pos", "value", "value_text", "src_row", "src_col"]]
    _say(verbose, t0, f"{len(values):,} values in {len(tables)} tables")

    # 5. vocabulary (generated on first build, then read from the editable CSV)
    vpath = conc / "vocabulary.csv"
    if vpath.exists():
        vocab = pd.read_csv(vpath, dtype={"code": str, "label": str}, keep_default_na=False)
        vocab["sign"] = vocab["sign"].astype(int)
        vocab["year"] = vocab["year"].astype(int)
        src = "read from"
    else:
        vocab = default_vocabulary(items, tables, values)
        conc.mkdir(parents=True, exist_ok=True)
        vocab.to_csv(vpath, index=False)
        src = "generated and written to"
    items, missing = attach_vocabulary(items, tables, vocab)
    _say(verbose, t0, f"vocabulary {src} {vpath} ({len(vocab)} entries; native items not covered: {len(missing)})")
    if len(missing):
        raise ValueError("Native items missing from vocabulary:\n" + missing.to_string(index=False))

    # 6. sectors
    sectors, tree2000, tree2018 = sector_register(parsed, raw)
    _say(verbose, t0, f"{len(sectors)} sectors in {sectors.groupby(['year', 'level']).ngroups} published lists")

    # 7. concordance
    from ..harmonize import Concordance
    units = pd.read_csv(conc / "units.csv", dtype=str, keep_default_na=False)
    problems = Concordance(units, sectors).validate()
    _say(verbose, t0, f"concordance: {len(units)} units; problems: {len(problems)}")
    if problems:
        raise ValueError("Invalid concordance:\n" + "\n".join(problems))

    # 8. issues
    issues = issue_register()

    # write everything except the parts that need the store
    for name, df in [("files", files), ("raw_cells", rc), ("merged_cells", merged), ("tables", tables),
                     ("items", items), ("values", values), ("vocabulary", vocab), ("sectors", sectors),
                     ("tree_2000", tree2000), ("tree_2018", tree2018), ("concordance_units", units),
                     ("issues", issues)]:
        _write(df, out, name)
    _say(verbose, t0, f"store written to {out}")

    # 9. combinations
    combos = Concordance(units, sectors).combinations()
    _write(combos, out, "combinations")
    _say(verbose, t0, f"group counts for {len(combos)} combinations of years")

    # 10. checks through the public API
    if run_checks:
        from ..store import Database
        res = checks_mod.run_checks(Database(out))
        _write(res, out, "checks")
        failed = res[~res.passed]
        unexplained = failed[failed.explained_by_issue == ""]
        _say(verbose, t0, f"{len(res)} checks run; failed: {len(failed)} "
                          f"({len(failed) - len(unexplained)} explained by the issue register, {len(unexplained)} unexplained)")
        if verbose and len(failed):
            print(failed[["check_id", "value", "threshold", "explained_by_issue"]].to_string(index=False))
        if len(unexplained):
            raise ValueError("Unexplained validation failures: " + "; ".join(unexplained.check_id))
    else:
        _write(pd.DataFrame(columns=["check_id", "description", "subject", "value", "threshold", "passed",
                                     "explained_by_issue", "note"]),
               out, "checks")
    return out
