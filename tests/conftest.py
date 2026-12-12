"""Shared fixtures. The tests read the store built by ``io-ph build``; they fail when
the store does not exist yet, with a message that says how to build it."""
import pytest

from io_ph import config


@pytest.fixture(scope="session")
def db():
    if not (config.processed_dir() / "tables.parquet").exists():
        pytest.fail("store not built; run `io-ph build` first")
    import io_ph
    return io_ph.open(missing="zero")
