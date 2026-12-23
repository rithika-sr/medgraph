"""The offline source: an in-memory SQLite copy of the Snowflake schema.

Filled from ``generate_dataset(seed)``. The repository's Snowflake SQL runs
against it unchanged except that identifiers are de-qualified
(MEDGRAPH_DB.CORE.X -> X) and ILIKE becomes LIKE, which is case-insensitive
for the ASCII data in SQLite. Used by the snapshot builder and by the API
when MEDGRAPH_SOURCE=offline.

SQLite stores dates and timestamps as ISO text, so rows read back differ in
type from Snowflake's; medgraph.manifest canonicalizes both to one form.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import date, datetime
from typing import Any

from medgraph.load_snowflake import DDL_FILE, TABLES, split_sql_statements
from medgraph.synthetic_data import generate_dataset

SEED = 42

_QUALIFIED = re.compile(r"\bMEDGRAPH_DB\.(?:CORE|ONTOLOGY)\.(\w+)", re.IGNORECASE)
_ILIKE = re.compile(r"\bILIKE\b", re.IGNORECASE)


def to_sqlite(sql: str) -> str:
    """Rewrite the repository's Snowflake SQL into the SQLite equivalent."""
    return _ILIKE.sub("LIKE", _QUALIFIED.sub(r"\1", sql))


def _value(v: Any) -> Any:
    # Store dates/timestamps as the ISO text FastAPI would emit for them.
    return v.isoformat() if isinstance(v, (date, datetime)) else v


class _Cursor:
    """The slice of the Snowflake DictCursor API that run_query uses."""

    def __init__(self, db: sqlite3.Connection) -> None:
        self._cur = db.cursor()

    @property
    def description(self):
        return self._cur.description

    def execute(self, sql: str, params=()) -> None:
        self._cur.execute(to_sqlite(sql), tuple(params or ()))

    def fetchall(self) -> list[dict[str, Any]]:
        # Snowflake returns unquoted identifiers upper-case.
        names = [d[0].upper() for d in self._cur.description]
        return [dict(zip(names, row)) for row in self._cur.fetchall()]

    def close(self) -> None:
        self._cur.close()


class SnapshotConnection:
    """In-memory stand-in for a SnowflakeConnection, loaded with seed-42 data."""

    def __init__(self, seed: int = SEED) -> None:
        self._db = sqlite3.connect(":memory:", check_same_thread=False)  # TestClient runs routes in a worker thread
        for stmt in split_sql_statements(DDL_FILE.read_text()):
            if stmt.upper().startswith("CREATE SCHEMA"):
                continue
            self._db.execute(to_sqlite(stmt))
        for name, rows in generate_dataset(seed=seed).items():
            if not rows:
                continue
            table = to_sqlite(TABLES[name])
            columns = list(rows[0])
            self._db.executemany(
                f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})",
                [tuple(_value(row[c]) for c in columns) for row in rows],
            )

    def cursor(self, _cursor_class=None) -> _Cursor:
        return _Cursor(self._db)

    def close(self) -> None:
        """The repository closes each connection it opens; keep the data alive."""


