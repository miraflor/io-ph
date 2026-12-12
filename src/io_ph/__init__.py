"""io-ph: Philippine input-output and supply-use tables from the PSA.

The package has three layers, each documented in its own module:

* :mod:`io_ph.build`     reads the PSA source files and writes the parquet store
                         (raw cells, interpreted values, registers, concordance, checks);
* :mod:`io_ph.store`     the :class:`Database` that answers queries about any year;
* :mod:`io_ph.series`    stitched time series built from the concordance
                         (:mod:`io_ph.harmonize`).

Quick start::

    import io_ph
    db = io_ph.open(missing="zero")
    db.transactions(2018)                    # published 240 x 240 transaction table
    db.inverse(2006)                         # Leontief inverse computed from 2006
    db.sut(2018).to_io("D")                  # supply and use -> industry x industry
    ts = db.series([1994, 2000, 2006, 2018], rule="tolerant")
    ts.panel("total_output")                 # output of each group in each year
"""
from .matrices import SUT, Table, coefficients, leontief, output_multipliers
from .store import Database, open

__all__ = ["Database", "open", "Table", "SUT", "coefficients", "leontief", "output_multipliers"]
__version__ = "0.1.0"
