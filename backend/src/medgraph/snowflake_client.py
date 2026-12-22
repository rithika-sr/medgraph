"""Thin Snowflake client for MedGraph (synthetic data only).

Credentials come from environment variables, loaded from backend/.env when
present. Values are never logged or printed.

Usage:
    uv run python -m medgraph.snowflake_client
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping, Sequence

import snowflake.connector
from dotenv import load_dotenv
from snowflake.connector import DictCursor, SnowflakeConnection

# backend/.env  (this file lives at backend/src/medgraph/snowflake_client.py)
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

REQUIRED_VARS = (
    "SNOWFLAKE_ACCOUNT",
    "SNOWFLAKE_USER",
    "SNOWFLAKE_PASSWORD",
    "SNOWFLAKE_ROLE",
    "SNOWFLAKE_WAREHOUSE",
    "SNOWFLAKE_DATABASE",
    "SNOWFLAKE_SCHEMA",
)


class MissingConfigError(RuntimeError):
    """Raised when required Snowflake environment variables are unset or empty."""


def _load_config() -> dict[str, str]:
    # Real environment variables take precedence over backend/.env.
    load_dotenv(ENV_FILE, override=False)
    config = {name: os.environ.get(name, "").strip() for name in REQUIRED_VARS}
    missing = [name for name, value in config.items() if not value]
    if missing:
        raise MissingConfigError(
            f"Missing Snowflake settings: {', '.join(missing)}. "
            f"Fill them in {ENV_FILE}."
        )
    return config


def connect(role: str | None = None) -> SnowflakeConnection:
    """Open a Snowflake connection from environment / backend/.env settings.

    ``role`` overrides SNOWFLAKE_ROLE for this connection (the API passes its
    read-only role). Uses qmark paramstyle, so bind values with ``?``.
    """
    cfg = _load_config()
    return snowflake.connector.connect(
        account=cfg["SNOWFLAKE_ACCOUNT"],
        user=cfg["SNOWFLAKE_USER"],
        password=cfg["SNOWFLAKE_PASSWORD"],
        role=role or cfg["SNOWFLAKE_ROLE"],
        warehouse=cfg["SNOWFLAKE_WAREHOUSE"],
        database=cfg["SNOWFLAKE_DATABASE"],
        schema=cfg["SNOWFLAKE_SCHEMA"],
        paramstyle="qmark",
        application="MedGraph",
        # Explicitly the connector's current default (True: check for running
        # async queries before logout). Setting it changes nothing; it only
        # silences the FutureWarning about the default changing later.
        enable_server_session_keep_alive_auto_detection=True,
    )


def run_query(
    sql: str,
    params: Sequence[Any] | Mapping[str, Any] | None = None,
    *,
    conn: SnowflakeConnection | None = None,
) -> list[dict[str, Any]]:
    """Execute one statement and return its rows as a list of dicts.

    Values must be passed through ``params`` (``?`` placeholders), never
    formatted into ``sql``. If ``conn`` is omitted, a connection is opened for
    this call and closed afterwards. The cursor is always closed.
    """
    owns_conn = conn is None
    if conn is None:
        conn = connect()
    try:
        cur = conn.cursor(DictCursor)
        try:
            cur.execute(sql, params)
            return list(cur.fetchall()) if cur.description else []
        finally:
            cur.close()
    finally:
        if owns_conn:
            conn.close()


def main() -> None:
    """CLI: connectivity check; prints version, role, warehouse and database."""
    rows = run_query(
        "SELECT CURRENT_VERSION() AS VERSION, CURRENT_ROLE() AS ROLE, "
        "CURRENT_WAREHOUSE() AS WAREHOUSE, CURRENT_DATABASE() AS DATABASE"
    )
    for key, value in rows[0].items():
        print(f"{key:<10} {value}")


if __name__ == "__main__":
    main()
