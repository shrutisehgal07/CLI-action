"""SQLite access: connection, schema init, named-query loader, transactions.

SQL lives in ``sql/`` (``schema.sql`` and one file per named query in
``sql/queries/``); every query is parameterised (plan P-04).
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Iterator

SCHEMA_VERSION = 1
SQL_DIR = Path(__file__).resolve().parents[2] / "sql"


def database_exists(path: Path) -> bool:
    """True when ``path`` is an existing file (never creates anything)."""
    return Path(path).is_file()


def connect(path: Path) -> sqlite3.Connection:
    """Open ``path`` (creating the file if absent) with foreign keys enforced.

    Callers that must not create a database check ``database_exists`` first.
    The connection is in autocommit mode; use ``transaction`` for atomic work.
    """
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """Create the schema on a fresh database; a no-op once initialised."""
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version == 0:
        # schema.sql ends with PRAGMA user_version = <SCHEMA_VERSION>
        conn.executescript((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
    elif version != SCHEMA_VERSION:
        raise RuntimeError(
            f"unsupported database version {version} (expected {SCHEMA_VERSION})"
        )


@lru_cache(maxsize=None)
def query(name: str) -> str:
    """Return the text of ``sql/queries/<name>.sql``."""
    return (SQL_DIR / "queries" / f"{name}.sql").read_text(encoding="utf-8")


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """BEGIN ... COMMIT, or ROLLBACK when the block raises."""
    conn.execute("BEGIN")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")
