"""Dataset generation metadata and a reproducible fingerprint.

    uv run python -m medgraph.manifest                       # seed 42, prints JSON
    uv run python -m medgraph.manifest --compare-snowflake   # read-only drift check

The fingerprint is a SHA-256 over every table, computed from row values in a
canonical form (columns sorted by name, values as text, rows sorted). The
same function runs over rows read back from Snowflake, so a match means
Snowflake holds exactly the generated dataset. --compare-snowflake only runs
SELECT statements through the read-only API role; it never writes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any

from medgraph import scenarios as sc

DATASET_VERSION = "v1"  # v0: the generator before Mission 01 (commit d7634b9)

Row = dict[str, Any]


def table_fingerprint(rows: list[Row]) -> str:
    """Order-independent SHA-256 of a table's values."""
    canon = sorted(
        json.dumps([[k, None if r[k] is None else str(r[k])] for k in sorted(r)]) for r in rows
    )
    return hashlib.sha256("\n".join(canon).encode()).hexdigest()


def dataset_fingerprint(tables: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(sorted(tables.items())).encode()).hexdigest()


def dataset_manifest(seed: int = 42) -> dict[str, Any]:
    from medgraph.synthetic_data import generate_dataset, scenario_subjects

    data = generate_dataset(seed)
    tables = {name: table_fingerprint(rows) for name, rows in data.items()}
    models = {s["system_id"]: s["model_name"] for s in data["PRODUCT_SYSTEMS"]}
    substitutions = [
        {"scenario": code, "authored_part": sc.FAILURE_MODE_BY_CODE[sc.SCENARIO_BY_CODE[code].failure_mode].part,
         "used_part_id": part["part_id"], "used_part": part["name"], "failure_mode": fm.code}
        for code, (part, fm) in scenario_subjects(data["PARTS"], models).items()
        if fm.code != sc.SCENARIO_BY_CODE[code].failure_mode
    ]
    edges: dict[str, int] = {}
    for r in data["ENTITY_RELATIONSHIPS"]:
        edges[r["relationship_code"]] = edges.get(r["relationship_code"], 0) + 1
    return {
        "dataset_version": DATASET_VERSION,
        "catalog_version": sc.CATALOG_VERSION,
        "generator": "medgraph.synthetic_data.generate_dataset",
        "seed": seed,
        "fingerprint": dataset_fingerprint(tables),
        "rows": {name: len(rows) for name, rows in data.items()},
        "edges": dict(sorted(edges.items())),
        "tables": tables,
        "derived_substitutions": substitutions,
    }


def snowflake_fingerprints() -> dict[str, tuple[int, str]]:
    """(row count, fingerprint) per table as Snowflake holds it. SELECT only."""
    from medgraph.api import repository
    from medgraph.load_snowflake import TABLES

    conn = repository.open_api_connection()
    try:
        out = {}
        for name, fq in TABLES.items():
            rows = repository._select(f"SELECT * FROM {fq}", conn=conn)
            out[name] = (len(rows), table_fingerprint(rows))
        return out
    finally:
        conn.close()


def compare_with_snowflake(seed: int = 42) -> dict[str, Any]:
    expected = dataset_manifest(seed)
    actual = snowflake_fingerprints()
    tables = {
        name: {"generated_rows": expected["rows"][name], "snowflake_rows": actual[name][0],
               "match": expected["tables"][name] == actual[name][1]}
        for name in expected["tables"]
    }
    return {
        "seed": seed,
        "generated_fingerprint": expected["fingerprint"],
        "snowflake_fingerprint": dataset_fingerprint({n: fp for n, (_, fp) in actual.items()}),
        "tables": tables,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print dataset metadata and fingerprint.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--compare-snowflake", action="store_true",
                        help="read-only: fingerprint Snowflake's tables and compare")
    args = parser.parse_args(argv)
    result = compare_with_snowflake(args.seed) if args.compare_snowflake else dataset_manifest(args.seed)
    print(json.dumps(result, indent=1))
    if args.compare_snowflake:
        return 0 if result["generated_fingerprint"] == result["snowflake_fingerprint"] else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
