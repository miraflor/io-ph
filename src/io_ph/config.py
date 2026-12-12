"""Where io-ph finds its files.

The repository keeps three kinds of files apart:

* ``data/raw/psa``     the PSA source files exactly as published (inputs, never edited);
* ``data/processed``   the parquet store written by ``io-ph build`` (outputs, can be rebuilt);
* ``concordance``      hand-maintained mapping tables (the cross-year concordance and the
                       vocabulary for rows and columns that are not sectors). These are the
                       only files a person is expected to edit.

The package assumes it runs from a clone of the repository (``pip install -e .``). Every
location can be overridden with an environment variable, which is useful when the data
live somewhere else or when tests need a temporary folder:

* ``IO_PH_DATA``          folder that contains ``raw/psa`` and ``processed``
* ``IO_PH_CONCORDANCE``   folder that contains ``units.csv`` and ``vocabulary.csv``
"""
from __future__ import annotations

import os
from pathlib import Path

#: Root of the repository: ``src/io_ph/config.py`` -> three levels up.
REPO_ROOT = Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    """Folder holding ``raw/`` and ``processed/`` (default: ``<repo>/data``)."""
    return Path(os.environ.get("IO_PH_DATA", REPO_ROOT / "data"))


def raw_dir() -> Path:
    """Folder with the PSA source files, organised by year."""
    return data_dir() / "raw" / "psa"


def processed_dir() -> Path:
    """Folder with the parquet store written by the build."""
    return data_dir() / "processed"


def concordance_dir() -> Path:
    """Folder with the editable mapping tables (``units.csv``, ``vocabulary.csv``)."""
    return Path(os.environ.get("IO_PH_CONCORDANCE", REPO_ROOT / "concordance"))
