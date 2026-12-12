"""Build the parquet store from the PSA source files.

Modules, in the order the build uses them:

* :mod:`~io_ph.build.specs`      where each table sits in its file, and what the file states
* :mod:`~io_ph.build.raw`        every non-empty cell of every spreadsheet (lossless layer)
* :mod:`~io_ph.build.parse`      interpretation of one table: row items, column items, values
* :mod:`~io_ph.build.registers`  table, item and sector registers; published classifications
* :mod:`~io_ph.build.vocab`      standard vocabulary for rows and columns that are not sectors
* :mod:`~io_ph.build.issues`     known problems in the published data
* :mod:`~io_ph.build.checks`     yes-or-no checks run on the finished store
* :mod:`~io_ph.build.pipeline`   the build itself (``io-ph build``)
"""
from .pipeline import build

__all__ = ["build"]
