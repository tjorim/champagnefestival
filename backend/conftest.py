"""Chooses the test database before ``tests/conftest.py`` imports the application.

The default is a throwaway SQLite file, so the suite needs no container (see ``app.db.sqlite_compat``).
CI also runs it against PostgreSQL, the production database, by setting ``TEST_DATABASE_URL``, for
example ``postgresql+asyncpg://postgres:postgres@localhost:5432/test_champagne``, a *separate*
database from the dev one. Create it once with:

    psql -h localhost -p 5432 -U postgres -c "CREATE DATABASE test_champagne;"

With pytest-xdist (the default for the full suite) every worker gets a database of its own:
the name of the database above plus ``_gw0``, ``_gw1`` and so on, recreated at the start of each run.

On SQLite the application's own engine (used by background workers and the outbox, which do not
go through the ``get_db`` override) has to point at the same file, so ``DATABASE_URL`` follows. It
follows in a worker too, whose database no other process may touch.
"""

from __future__ import annotations

import atexit
import os
import shutil
import tempfile
from pathlib import Path

import pytest

if "TEST_DATABASE_URL" not in os.environ:
    # A directory per run: runs in two worktrees at once must not share a file. xdist workers inherit the variable.
    _directory = tempfile.mkdtemp(prefix="test_champagne_")
    atexit.register(shutil.rmtree, _directory, ignore_errors=True)
    os.environ["TEST_DATABASE_URL"] = f"sqlite+aiosqlite:///{Path(_directory) / 'test_champagne.db'}"


def _assert_test_database_url(url: str) -> None:
    """Raise RuntimeError if *url* does not look like a safe test database.

    We require the database name to contain the word "test" OR the host to be
    localhost/127.0.0.1 — as a last-resort guard against accidentally running
    drop_all() or DROP DATABASE against a production database.
    """
    from sqlalchemy.engine import make_url

    parsed = make_url(url)
    host = (parsed.host or "").lower()
    dbname = (parsed.database or "").lower()

    is_local = host in ("localhost", "127.0.0.1", "::1")
    is_test_db = "test" in dbname
    if not (is_local or is_test_db):
        raise RuntimeError(
            f"TEST_DATABASE_URL ({url!r}) does not appear to be a safe test database. "
            "The host must be localhost or the database name must contain 'test'. "
            "Refusing to drop anything to protect production data."
        )


def _worker_database_url(url: str, worker: str) -> str:
    """Return *url* with the database of xdist worker *worker*, creating it on PostgreSQL."""
    from sqlalchemy.engine import make_url

    base = make_url(url)
    if base.drivername.startswith("sqlite"):
        file = Path(base.database or "")
        return base.set(database=str(file.with_stem(f"{file.stem}_{worker}"))).render_as_string(hide_password=False)

    import psycopg
    from psycopg import sql

    own = base.set(database=f"{base.database}_{worker}")
    name = sql.Identifier(own.database or "")
    server = base.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(server, autocommit=True) as connection:
        connection.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        connection.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(name))
    return own.render_as_string(hide_password=False)


_assert_test_database_url(os.environ["TEST_DATABASE_URL"])  # before anything below or in the fixtures drops data

_worker = os.environ.get("PYTEST_XDIST_WORKER")
if _worker:
    os.environ["TEST_DATABASE_URL"] = _worker_database_url(os.environ["TEST_DATABASE_URL"], _worker)
if _worker or os.environ["TEST_DATABASE_URL"].startswith("sqlite"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]


def pytest_xdist_auto_num_workers(config: pytest.Config) -> int | None:
    """One worker per CPU for the full suite, none for a selection: starting the workers takes longer than a few tests.

    An `-n` on the command line decides for itself.
    """
    arguments = config.invocation_params.args
    if any(str(argument).startswith(("-n", "--numprocesses")) for argument in arguments):
        return None
    options = config.option
    selection = options.keyword or options.markexpr or options.lf or options.collectonly
    full = config.args_source is pytest.Config.ArgsSource.TESTPATHS and not selection
    return None if full else 0
