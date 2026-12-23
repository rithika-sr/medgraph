"""Load the deterministic synthetic dataset into Snowflake.

Runs snowflake/setup/002_core_schema.sql, then for each table TRUNCATEs and
bulk-inserts the generated rows with qmark-bound executemany. Rerunnable:
every run leaves the same contents.

    uv run python -m medgraph.load_snowflake
    uv run python -m medgraph.load_snowflake --dry-run   # no connection, no writes

The dry run prints what a load would write (tables, row counts, dataset
fingerprint) without opening a connection. See
docs/engineering/SNOWFLAKE_RELOAD_PLAN.md before reloading a shared account.
"""

from __future__ import annotations

import sys
from pathlib import Path

from snowflake.connector import SnowflakeConnection

from medgraph.snowflake_client import connect, run_query
from medgraph.synthetic_data import generate_dataset

# backend/src/medgraph/load_snowflake.py -> repo root is parents[3]
DDL_FILE = Path(__file__).resolve().parents[3] / "snowflake" / "setup" / "002_core_schema.sql"

# Fully qualified targets, in parent-before-child order. Identifiers are fixed
# constants here, never derived from data.
TABLES = {
    "DEPARTMENTS": "MEDGRAPH_DB.CORE.DEPARTMENTS",
    "HOSPITAL_SITES": "MEDGRAPH_DB.CORE.HOSPITAL_SITES",
    "FIELD_SERVICE_ENGINEERS": "MEDGRAPH_DB.CORE.FIELD_SERVICE_ENGINEERS",
    "PRODUCT_SYSTEMS": "MEDGRAPH_DB.CORE.PRODUCT_SYSTEMS",
    "PARTS": "MEDGRAPH_DB.CORE.PARTS",
    "SERVICE_PROCEDURES": "MEDGRAPH_DB.CORE.SERVICE_PROCEDURES",
    "KNOWLEDGE_ARTICLES": "MEDGRAPH_DB.CORE.KNOWLEDGE_ARTICLES",
    "INCIDENTS": "MEDGRAPH_DB.CORE.INCIDENTS",
    "WORK_ORDERS": "MEDGRAPH_DB.CORE.WORK_ORDERS",
    "ENTITY_RELATIONSHIPS": "MEDGRAPH_DB.ONTOLOGY.ENTITY_RELATIONSHIPS",
}


def split_sql_statements(text: str) -> list[str]:
    """Drop full-line ``--`` comments, then split on semicolons."""
    body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("--"))
    return [stmt.strip() for stmt in body.split(";") if stmt.strip()]


def run_ddl(conn: SnowflakeConnection, ddl_file: Path = DDL_FILE) -> int:
    """Run every statement of the (idempotent) DDL file; return how many ran."""
    statements = split_sql_statements(ddl_file.read_text())
    for stmt in statements:
        run_query(stmt, conn=conn)
    return len(statements)


def load_table(conn: SnowflakeConnection, fq_table: str, rows: list[dict]) -> int:
    """TRUNCATE ``fq_table`` and insert ``rows`` with one bound executemany."""
    run_query(f"TRUNCATE TABLE {fq_table}", conn=conn)
    if not rows:
        return 0
    columns = list(rows[0])
    sql = (
        f"INSERT INTO {fq_table} ({', '.join(columns)}) "
        f"VALUES ({', '.join('?' for _ in columns)})"
    )
    values = [tuple(row[c] for c in columns) for row in rows]
    cur = conn.cursor()
    try:
        cur.executemany(sql, values)
        return cur.rowcount
    finally:
        cur.close()


def load_all(seed: int = 42) -> dict[str, int]:
    """Create tables if needed, then truncate and reload all of them."""
    data = generate_dataset(seed=seed)
    conn = connect()
    try:
        run_ddl(conn)
        return {name: load_table(conn, fq, data[name]) for name, fq in TABLES.items()}
    finally:
        conn.close()


def dry_run(seed: int = 42) -> str:
    """Describe the load without connecting: target tables, rows and fingerprints."""
    from medgraph.manifest import expected_manifest

    m = expected_manifest(seed)
    tables = m["content"]["tables"]
    width = max(len(fq) for fq in TABLES.values())
    lines = [f"DRY RUN: nothing is written. dataset {m['dataset']['version']} seed {m['dataset']['seed']}",
             f"fingerprint {m['content']['fingerprint']}",
             f"graph fingerprint {m['reasoning']['fingerprint']}",
             f"{'table':<{width}}  rows to load  table sha256"]
    lines += [f"{fq:<{width}}  {tables[name]['rows']:>12}  {tables[name]['fingerprint'][:16]}"
              for name, fq in TABLES.items()]
    return "\n".join(lines)


def main() -> None:
    """CLI: load all tables and print row counts (or --dry-run)."""
    if "--dry-run" in sys.argv[1:]:
        print(dry_run())
        return
    counts = load_all()
    width = max(len(fq) for fq in TABLES.values())
    print(f"{'table':<{width}}  rows loaded")
    for name, fq in TABLES.items():
        print(f"{fq:<{width}}  {counts[name]:>11}")
    print(f"{'TOTAL':<{width}}  {sum(counts.values()):>11}")


if __name__ == "__main__":
    main()
