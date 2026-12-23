"""Dataset identity: the typed row contract, canonical fingerprints and the expected manifest.

    uv run python -m medgraph.manifest            # print the identity of the generated dataset
    uv run python -m medgraph.manifest --write    # rewrite data/manifests/medgraph-v1-seed42.json
    uv run python -m medgraph.manifest --check    # exit 1 if the committed manifest is stale

Canonical form (``CANONICALIZATION``):

- Columns are the declared ``SCHEMA`` columns, exactly; a missing or extra
  column is a SchemaError. Keys are lower-case.
- ``str`` values must be Python strings and are kept as is (UTF-8, no
  trimming or case folding).
- ``date`` values are a ``date`` or ISO ``YYYY-MM-DD`` text, written as
  ``YYYY-MM-DD``.
- ``timestamp`` values are a naive ``datetime`` or ISO text (``T`` or space
  separator), written as ``YYYY-MM-DD HH:MM:SS`` with ``.ffffff`` only when
  microseconds are non-zero. Time-zone-aware values are rejected: the
  warehouse columns are TIMESTAMP_NTZ.
- ``None`` is JSON ``null``. There are no numeric columns.
- A row is the JSON array of ``[column, value]`` pairs in column-name order.
  A table's fingerprint is the SHA-256 of its sorted row texts joined by
  newlines, so row order does not matter. The dataset fingerprint is the
  SHA-256 of the sorted ``(table, table fingerprint)`` pairs.

The fingerprint covers every column of every row of the ten tables. It does
not cover the DDL (types, constraints), the ontology or the reasoner; those
have their own fingerprints in the manifest. Nothing time-dependent enters
any fingerprint.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

from medgraph import scenarios as sc

DATASET_ID = "medgraph-synthetic-field-service"
DATASET_VERSION = "v1"  # v0: the generator before Mission 01 (commit d7634b9)
SCHEMA_VERSION = 1  # bump when SCHEMA changes
MANIFEST_FORMAT = 2
CANONICALIZATION = "medgraph-canon/1"
DEFAULT_SEED = 42

REPO_ROOT = Path(__file__).resolve().parents[3]
EXPECTED_MANIFEST_FILE = REPO_ROOT / "data" / "manifests" / f"medgraph-{DATASET_VERSION}-seed{DEFAULT_SEED}.json"
ONTOLOGY_FILES = (REPO_ROOT / "ontology" / "medgraph.ttl", REPO_ROOT / "ontology" / "shapes.ttl")

Row = dict[str, Any]

# Table -> ((column, kind), ...). Mirrors snowflake/setup/002_core_schema.sql.
SCHEMA: dict[str, tuple[tuple[str, str], ...]] = {
    "DEPARTMENTS": (("department_id", "str"), ("name", "str")),
    "HOSPITAL_SITES": (("site_id", "str"), ("name", "str"), ("city", "str"), ("region", "str")),
    "FIELD_SERVICE_ENGINEERS": (("engineer_id", "str"), ("name", "str"), ("employed_by_department_id", "str")),
    "PRODUCT_SYSTEMS": (("system_id", "str"), ("model_name", "str"), ("serial_number", "str"),
                        ("installed_at_site_id", "str")),
    "PARTS": (("part_id", "str"), ("name", "str"), ("criticality", "str"), ("part_of_system_id", "str")),
    "SERVICE_PROCEDURES": (("procedure_id", "str"), ("title", "str"), ("body_text", "str")),
    "KNOWLEDGE_ARTICLES": (("article_id", "str"), ("title", "str"), ("body_text", "str"),
                           ("published_on", "date")),
    "INCIDENTS": (("incident_id", "str"), ("title", "str"), ("severity", "str"),
                  ("affects_equipment_id", "str"), ("affects_equipment_class", "str"),
                  ("created_at", "timestamp")),
    "WORK_ORDERS": (("work_order_id", "str"), ("status", "str"), ("assigned_to_engineer_id", "str"),
                    ("addresses_incident_id", "str"), ("created_at", "timestamp")),
    "ENTITY_RELATIONSHIPS": (("source_id", "str"), ("source_class", "str"), ("relationship_code", "str"),
                             ("target_id", "str"), ("target_class", "str")),
}
PRIMARY_KEYS: dict[str, tuple[str, ...]] = {
    "DEPARTMENTS": ("department_id",),
    "HOSPITAL_SITES": ("site_id",),
    "FIELD_SERVICE_ENGINEERS": ("engineer_id",),
    "PRODUCT_SYSTEMS": ("system_id",),
    "PARTS": ("part_id",),
    "SERVICE_PROCEDURES": ("procedure_id",),
    "KNOWLEDGE_ARTICLES": ("article_id",),
    "INCIDENTS": ("incident_id",),
    "WORK_ORDERS": ("work_order_id",),
    "ENTITY_RELATIONSHIPS": ("relationship_code", "source_class", "source_id", "target_class", "target_id"),
}


class SchemaError(ValueError):
    """A row does not satisfy the typed row contract."""


class ManifestError(ValueError):
    """The expected manifest is unreadable or of an unsupported format."""


# --- Row contract ------------------------------------------------------------------


def _as_date(value: Any) -> date:
    if isinstance(value, datetime):
        raise SchemaError(f"expected a date, got a timestamp {value!r}")
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise SchemaError(f"expected a date, got {type(value).__name__} {value!r}")


def _as_timestamp(value: Any) -> datetime:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            raise SchemaError(f"expected an ISO timestamp, got {value!r}") from None
    if not isinstance(value, datetime):
        raise SchemaError(f"expected a timestamp, got {type(value).__name__} {value!r}")
    if value.tzinfo is not None:
        raise SchemaError(f"timestamps are TIMESTAMP_NTZ; got a time-zone-aware value {value!r}")
    return value


def typed_value(kind: str, value: Any) -> Any:
    """``value`` as the Python type of ``kind`` (str, date or naive datetime)."""
    if value is None:
        return None
    if kind == "str":
        if not isinstance(value, str):
            raise SchemaError(f"expected text, got {type(value).__name__} {value!r}")
        return value
    if kind == "date":
        return _as_date(value)
    if kind == "timestamp":
        return _as_timestamp(value)
    raise SchemaError(f"unknown column kind {kind!r}")


def canonical_value(kind: str, value: Any) -> str | None:
    typed = typed_value(kind, value)
    if typed is None or kind == "str":
        return typed
    return typed.isoformat() if kind == "date" else typed.isoformat(sep=" ")


def _check_columns(table: str, row: Row) -> None:
    if table not in SCHEMA:
        raise SchemaError(f"unknown table {table}")
    expected = {c for c, _ in SCHEMA[table]}
    actual = set(row)
    if actual != expected:
        missing, extra = sorted(expected - actual), sorted(actual - expected)
        raise SchemaError(f"{table}: missing columns {missing}, unexpected columns {extra}")


def canonical_row(table: str, row: Row) -> dict[str, str | None]:
    """The row's canonical text form; raises SchemaError."""
    _check_columns(table, row)
    try:
        return {c: canonical_value(kind, row[c]) for c, kind in SCHEMA[table]}
    except SchemaError as exc:
        raise SchemaError(f"{table} {row_key(table, row)}: {exc}") from None


def typed_dataset(data: dict[str, list[Row]]) -> dict[str, list[Row]]:
    """Every table with values converted to the contract's Python types, in key order.

    The graph is built from this form, so it is identical whichever source
    the rows came from.
    """
    missing = [t for t in SCHEMA if t not in data]
    if missing:
        raise SchemaError(f"missing tables {missing}")
    out: dict[str, list[Row]] = {}
    for table, columns in SCHEMA.items():
        rows = []
        for row in data[table]:
            _check_columns(table, row)
            rows.append({c: typed_value(kind, row[c]) for c, kind in columns})
        out[table] = sorted(rows, key=lambda r, t=table: row_key(t, r))
    return out


def row_key(table: str, row: Row) -> str:
    """Stable identifier of a row: its primary key, or the edge for relationships."""
    if table == "ENTITY_RELATIONSHIPS":
        return (f"{row.get('relationship_code')}:{row.get('source_class')}/{row.get('source_id')}"
                f"->{row.get('target_class')}/{row.get('target_id')}")
    return str(row.get(PRIMARY_KEYS[table][0]))


def _row_text(canon: dict[str, str | None]) -> str:
    return json.dumps([[k, canon[k]] for k in sorted(canon)])


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def table_identity(table: str, rows: list[Row]) -> dict[str, Any]:
    """Row count, fingerprint and a short digest per row key for one table."""
    texts = {}
    for row in rows:
        key = row_key(table, row)
        if key in texts:
            raise SchemaError(f"{table}: duplicate key {key}")
        texts[key] = _row_text(canonical_row(table, row))
    return {
        "rows": len(texts),
        "fingerprint": _sha("\n".join(sorted(texts.values()))),
        "row_digests": {k: _sha(t)[:16] for k, t in sorted(texts.items())},
    }


def table_fingerprint(table: str, rows: list[Row]) -> str:
    return table_identity(table, rows)["fingerprint"]


def dataset_fingerprint(table_fingerprints: dict[str, str]) -> str:
    return _sha(json.dumps(sorted(table_fingerprints.items())))


def content_identity(data: dict[str, list[Row]]) -> dict[str, Any]:
    missing = [t for t in SCHEMA if t not in data]
    if missing:
        raise SchemaError(f"missing tables {missing}")
    tables = {t: table_identity(t, data[t]) for t in SCHEMA}
    return {
        "canonicalization": CANONICALIZATION,
        "fingerprint": dataset_fingerprint({t: v["fingerprint"] for t, v in tables.items()}),
        "tables": tables,
    }


# --- Ontology and graph identity --------------------------------------------------------


def ontology_fingerprint() -> str:
    """SHA-256 of the ontology and shapes as canonical N-Triples (blank nodes relabelled)."""
    from rdflib import Graph
    from rdflib.compare import to_canonical_graph

    lines = []
    for path in ONTOLOGY_FILES:
        canon = to_canonical_graph(Graph().parse(path, format="turtle"))
        lines.append(f"# {path.name}")
        lines.extend(sorted(f"{s.n3()} {p.n3()} {o.n3()} ." for s, p, o in canon))
    return _sha("\n".join(lines))


def _nt(triple) -> str:
    s, p, o = triple
    return f"{s.n3()} {p.n3()} {o.n3()}"


def graph_identity(asserted, inferred, proofs) -> dict[str, Any]:
    """Counts and a fingerprint over asserted triples, inferred triples and every proof."""
    lines = sorted(f"A {_nt(t)}" for t in asserted)
    for p in proofs:
        lines.append(" | ".join([f"P {p['rule']} {_nt(p['inferred'])}",
                                 *(f"from {_nt(t)}" for t in p["from"]),
                                 *(f"axiom {_nt(t)}" for t in p["axioms"])]))
    return {
        "asserted": len(asserted),
        "inferred": len(inferred),
        "by_rule": {r: sum(p["rule"] == r for p in proofs) for r in ("R1", "R2", "R3")},
        "fingerprint": _sha("\n".join(lines)),
    }


def build_graph(typed: dict[str, list[Row]]):
    """(asserted, inferred, proofs) from rows in the typed form."""
    from medgraph.graph.build_graph import build_asserted_graph
    from medgraph.graph.reasoner import load_ontology, reason

    asserted = build_asserted_graph(typed)
    inferred, proofs = reason(asserted, load_ontology())
    return asserted, inferred, proofs


# --- Manifest ------------------------------------------------------------------------


def expected_manifest(seed: int = DEFAULT_SEED) -> dict[str, Any]:
    """The full identity of the dataset the code generates for ``seed``. No timestamps."""
    from medgraph.graph.reasoner import REASONER_PROFILE
    from medgraph.synthetic_data import generate_dataset, scenario_subjects
    from medgraph.validation import load_ground_truth, validate_dataset

    data = generate_dataset(seed)
    content = content_identity(data)
    asserted, inferred, proofs = build_graph(typed_dataset(data))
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
    ground_truth = load_ground_truth() if seed == DEFAULT_SEED else None
    violations = validate_dataset(data, ground_truth=ground_truth)
    return {
        "manifest_format": MANIFEST_FORMAT,
        "dataset": {
            "id": DATASET_ID,
            "version": DATASET_VERSION,
            "seed": seed,
            "schema_version": SCHEMA_VERSION,
            "catalog_version": sc.CATALOG_VERSION,
            "generator": "medgraph.synthetic_data.generate_dataset",
        },
        "content": content,
        "counts": {
            "entities": sum(len(data[t]) for t in SCHEMA if t != "ENTITY_RELATIONSHIPS"),
            "rows": {t: len(data[t]) for t in SCHEMA},
            "relationships": dict(sorted(edges.items())),
        },
        "ontology": {"fingerprint": ontology_fingerprint(), "files": [p.name for p in ONTOLOGY_FILES]},
        "reasoning": {"profile": REASONER_PROFILE, **graph_identity(asserted, inferred, proofs)},
        "validation": {
            "status": "passed" if not violations else "failed",
            "violations": len(violations),
            "rule_sets": ["schema", "consistency", "inference"] + (["ground_truth v1"] if ground_truth else []),
        },
        "derived_substitutions": substitutions,
    }


def identity_summary(manifest: dict[str, Any]) -> dict[str, Any]:
    """The short identity block shown in /ready and the snapshot."""
    return {
        "id": manifest["dataset"]["id"],
        "version": manifest["dataset"]["version"],
        "seed": manifest["dataset"]["seed"],
        "fingerprint": manifest["content"]["fingerprint"],
        "graph_fingerprint": manifest["reasoning"]["fingerprint"],
        "ontology_fingerprint": manifest["ontology"]["fingerprint"],
        "reasoner_profile": manifest["reasoning"]["profile"],
    }


def render_manifest(manifest: dict[str, Any]) -> str:
    return json.dumps(manifest, indent=1, ensure_ascii=False) + "\n"


def load_expected_manifest(path: Path = EXPECTED_MANIFEST_FILE) -> dict[str, Any] | None:
    """The committed expected manifest; None if the file does not exist. ManifestError if unusable."""
    if not path.exists():
        return None
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ManifestError(f"cannot read {path.name}: {type(exc).__name__}") from None
    required = ("manifest_format", "dataset", "content", "ontology", "reasoning")
    if not isinstance(manifest, dict) or any(k not in manifest for k in required):
        raise ManifestError(f"{path.name} lacks one of {required}")
    if manifest["manifest_format"] != MANIFEST_FORMAT:
        raise ManifestError(f"{path.name} has format {manifest['manifest_format']}, expected {MANIFEST_FORMAT}")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dataset identity and the expected manifest.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true", help="rewrite the committed expected manifest")
    group.add_argument("--check", action="store_true", help="exit 1 if the committed manifest is stale")
    group.add_argument("--compare-snowflake", action="store_true",
                       help="read-only: same as python -m medgraph.reconcile --source snowflake")
    args = parser.parse_args(argv)
    if args.compare_snowflake:
        from medgraph.reconcile import main as reconcile_main

        return reconcile_main(["--source", "snowflake"])
    manifest = expected_manifest(args.seed)
    if args.write:
        EXPECTED_MANIFEST_FILE.parent.mkdir(parents=True, exist_ok=True)
        EXPECTED_MANIFEST_FILE.write_text(render_manifest(manifest), encoding="utf-8")
        print(f"wrote {EXPECTED_MANIFEST_FILE.relative_to(REPO_ROOT)}")
        return 0
    if args.check:
        committed = EXPECTED_MANIFEST_FILE.read_text(encoding="utf-8") if EXPECTED_MANIFEST_FILE.exists() else ""
        fresh = committed == render_manifest(manifest)
        print("expected manifest is up to date" if fresh else "expected manifest is STALE: run --write and review")
        return 0 if fresh else 1
    print(json.dumps({**identity_summary(manifest), "counts": manifest["counts"],
                      "validation": manifest["validation"],
                      "tables": {t: v["fingerprint"][:16] for t, v in manifest["content"]["tables"].items()}},
                     indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
