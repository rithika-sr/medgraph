"""Offline tests for the Snowflake client: no network, no credentials.

snowflake.connector.connect is replaced by a recorder, and backend/.env is
pointed at a path that does not exist, so only the fake values set here are
ever read.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from medgraph import snowflake_client

FAKE_ENV = {
    "SNOWFLAKE_ACCOUNT": "fake-account",
    "SNOWFLAKE_USER": "fake-user",
    "SNOWFLAKE_PASSWORD": "fake-password",
    "SNOWFLAKE_ROLE": "FAKE_SETUP_ROLE",
    "SNOWFLAKE_WAREHOUSE": "FAKE_WH",
    "SNOWFLAKE_DATABASE": "FAKE_DB",
    "SNOWFLAKE_SCHEMA": "FAKE_SCHEMA",
}


@pytest.fixture
def fake_env(monkeypatch, tmp_path):
    monkeypatch.setattr(snowflake_client, "ENV_FILE", tmp_path / "missing.env")
    for name, value in FAKE_ENV.items():
        monkeypatch.setenv(name, value)


@pytest.fixture
def recorded_connect(monkeypatch, fake_env):
    calls: list[dict] = []
    monkeypatch.setattr(
        snowflake_client.snowflake.connector, "connect", lambda **kw: calls.append(kw) or object()
    )
    return calls


def test_connect_sets_keep_alive_detection_explicitly(recorded_connect):
    snowflake_client.connect()
    (kwargs,) = recorded_connect
    assert kwargs["enable_server_session_keep_alive_auto_detection"] is True
    assert kwargs["paramstyle"] == "qmark"
    assert kwargs["role"] == "FAKE_SETUP_ROLE"


def test_connect_role_argument_overrides_configured_role(recorded_connect):
    snowflake_client.connect(role="MEDGRAPH_READER")
    assert recorded_connect[0]["role"] == "MEDGRAPH_READER"


def test_missing_settings_are_named_without_values(monkeypatch, fake_env):
    monkeypatch.delenv("SNOWFLAKE_PASSWORD")
    monkeypatch.setenv("SNOWFLAKE_USER", "   ")  # whitespace-only counts as missing
    with pytest.raises(snowflake_client.MissingConfigError) as exc:
        snowflake_client.connect()
    message = str(exc.value)
    assert "SNOWFLAKE_PASSWORD" in message and "SNOWFLAKE_USER" in message
    assert "SNOWFLAKE_ACCOUNT" not in message
    assert "fake-account" not in message


class FakeCursor:
    def __init__(self, rows, description=True, fail=False):
        self.rows, self.description, self.fail = rows, description, fail
        self.executed: list[tuple] = []
        self.closed = False

    def execute(self, sql, params):
        if self.fail:
            raise RuntimeError("boom")
        self.executed.append((sql, params))

    def fetchall(self):
        return self.rows

    def close(self):
        self.closed = True


class FakeConn:
    def __init__(self, cursor):
        self._cursor, self.closed = cursor, False

    def cursor(self, _cursor_class):
        return self._cursor

    def close(self):
        self.closed = True


def test_run_query_binds_params_and_closes_what_it_opened(monkeypatch):
    cur = FakeCursor([{"X": 1}])
    conn = FakeConn(cur)
    monkeypatch.setattr(snowflake_client, "connect", lambda: conn)
    rows = snowflake_client.run_query("SELECT ? AS X", (1,))
    assert rows == [{"X": 1}]
    assert cur.executed == [("SELECT ? AS X", (1,))]
    assert cur.closed and conn.closed


def test_run_query_leaves_a_passed_connection_open():
    cur = FakeCursor([], description=None)
    conn = FakeConn(cur)
    assert snowflake_client.run_query("USE SECONDARY ROLES NONE", conn=conn) == []
    assert cur.closed and not conn.closed


def test_run_query_closes_cursor_and_connection_on_error(monkeypatch):
    cur = FakeCursor([], fail=True)
    conn = FakeConn(cur)
    monkeypatch.setattr(snowflake_client, "connect", lambda: conn)
    with pytest.raises(RuntimeError):
        snowflake_client.run_query("SELECT 1")
    assert cur.closed and conn.closed


def test_env_file_points_at_backend_dotenv():
    assert snowflake_client.ENV_FILE == Path(__file__).resolve().parents[1] / ".env"
