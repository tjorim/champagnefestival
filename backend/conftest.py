"""Chooses the test database before ``tests/conftest.py`` imports the application.

The default is a throwaway SQLite file, so the suite needs no container (see ``app.db.sqlite_compat``).
CI also runs it against PostgreSQL, the production database, by setting ``TEST_DATABASE_URL``, for
example ``postgresql+asyncpg://postgres:postgres@localhost:5432/test_champagne``, a *separate*
database from the dev one. Create it once with:

    psql -h localhost -p 5432 -U postgres -c "CREATE DATABASE test_champagne;"

With pytest-xdist (``uv run pytest -n auto``, as CI does) every worker gets a database of its own:
the name of the database above plus ``_gw0``, ``_gw1`` and so on, recreated at the start of each run.

On SQLite the application's own engine (used by background workers and the outbox, which do not
go through the ``get_db`` override) has to point at the same file, so ``DATABASE_URL`` follows. It
follows in a worker too, whose database no other process may touch.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

os.environ.setdefault("TEST_DATABASE_URL", f"sqlite+aiosqlite:///{Path(tempfile.gettempdir()) / 'test_champagne.db'}")


def _worker_database_url(url: str, worker: str) -> str:
    """Return *url* with the database of xdist worker *worker*, creating it on PostgreSQL."""
    from sqlalchemy.engine import make_url

    base = make_url(url)
    if base.drivername.startswith("sqlite"):
        file = Path(base.database or "")
        return base.set(database=str(file.with_stem(f"{file.stem}_{worker}"))).render_as_string(hide_password=False)

    import psycopg
    from psycopg import sql

    # `tests/conftest.py` refuses a database that is not local or not named "test" before it drops anything.
    own = base.set(database=f"{base.database}_{worker}")
    name = sql.Identifier(own.database or "")
    server = base.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(server, autocommit=True) as connection:
        connection.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        connection.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(name))
    return own.render_as_string(hide_password=False)


_worker = os.environ.get("PYTEST_XDIST_WORKER")
if _worker:
    os.environ["TEST_DATABASE_URL"] = _worker_database_url(os.environ["TEST_DATABASE_URL"], _worker)
if _worker or os.environ["TEST_DATABASE_URL"].startswith("sqlite"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
