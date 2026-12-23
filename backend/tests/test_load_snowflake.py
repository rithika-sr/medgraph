"""Offline tests for the Snowflake loader and setup SQL: no network, no credentials."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from medgraph import load_snowflake
from medgraph.load_snowflake import DDL_FILE, TABLES, load_table, run_ddl, split_sql_statements
from medgraph.synthetic_data import generate_dataset

SETUP_DIR = Path(__file__).resolve().parents[2] / "snowflake" / "setup"
SETUP_FILES = sorted(SETUP_DIR.glob("*.sql"))


def test_split_drops_full_line_comments_and_blank_statements():
    sql = "-- header; with a semicolon\nSELECT 1;\n\n  -- indented comment\nSELECT 2 ;\n;\n"
    assert split_sql_statements(sql) == ["SELECT 1", "SELECT 2"]


def test_setup_files_exist_in_order():
    assert [f.name for f in SETUP_FILES] == [
        "001_account_setup.sql", "002_core_schema.sql", "003_api_reader_role.sql"
    ]
    assert DDL_FILE in SETUP_FILES


@pytest.mark.parametrize("path", SETUP_FILES, ids=lambda p: p.name)
def test_setup_sql_is_idempotent_and_splits_cleanly(path):
    statements = split_sql_statements(path.read_text())
    assert statements
    for stmt in statements:
        assert "--" not in stmt, "a comment survived the split (inline comment with ';'?)"
        assert not re.search(r"\bCREATE\s+OR\s+REPLACE\b", stmt, re.I), stmt
        if re.match(r"CREATE\b", stmt, re.I):
            assert re.search(r"\bIF\s+NOT\s+EXISTS\b", stmt, re.I), stmt


def test_core_schema_creates_every_loaded_table():
    ddl = " ".join(split_sql_statements(DDL_FILE.read_text())).upper()
    for fq in TABLES.values():
        assert f"CREATE TABLE IF NOT EXISTS {fq}" in ddl, fq


def test_loader_tables_match_the_generated_dataset():
    assert set(TABLES) == set(generate_dataset(seed=42))


class RecordingCursor:
    def __init__(self, log):
        self.log, self.rowcount, self.closed = log, 0, False

    def executemany(self, sql, values):
        self.log.append(("executemany", sql, values))
        self.rowcount = len(values)

    def close(self):
        self.closed = True


class RecordingConn:
    def __init__(self):
        self.log: list[tuple] = []
        self.cursors: list[RecordingCursor] = []

    def cursor(self):
        cur = RecordingCursor(self.log)
        self.cursors.append(cur)
        return cur


@pytest.fixture
def recorded_queries(monkeypatch):
    def fake_run_query(sql, params=None, *, conn):
        conn.log.append(("run_query", sql, params))
        return []

    monkeypatch.setattr(load_snowflake, "run_query", fake_run_query)


def test_load_table_truncates_then_inserts_with_bound_values(recorded_queries):
    conn = RecordingConn()
    rows = [{"ID": "X-1", "NAME": "a"}, {"ID": "X-2", "NAME": "b'; DROP TABLE T; --"}]
    assert load_table(conn, "DB.S.T", rows) == 2
    assert conn.log[0] == ("run_query", "TRUNCATE TABLE DB.S.T", None)
    kind, sql, values = conn.log[1]
    assert kind == "executemany"
    assert sql == "INSERT INTO DB.S.T (ID, NAME) VALUES (?, ?)"
    assert values == [("X-1", "a"), ("X-2", "b'; DROP TABLE T; --")]
    assert all(c.closed for c in conn.cursors)


def test_load_table_with_no_rows_only_truncates(recorded_queries):
    conn = RecordingConn()
    assert load_table(conn, "DB.S.T", []) == 0
    assert conn.log == [("run_query", "TRUNCATE TABLE DB.S.T", None)]


def test_run_ddl_runs_every_statement_in_order(recorded_queries):
    conn = RecordingConn()
    count = run_ddl(conn)
    assert count == len(split_sql_statements(DDL_FILE.read_text())) == len(conn.log)
    assert [entry[1] for entry in conn.log] == split_sql_statements(DDL_FILE.read_text())


def test_dry_run_describes_the_load_without_connecting(monkeypatch):
    import medgraph.load_snowflake as loader

    def refuse(*_a, **_k):
        raise AssertionError("dry run must not connect")

    monkeypatch.setattr(loader, "connect", refuse)
    monkeypatch.setattr(loader, "run_query", refuse)
    text = loader.dry_run(42)
    assert text.startswith("DRY RUN: nothing is written")
    for fq in loader.TABLES.values():
        assert fq in text
