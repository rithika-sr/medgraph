"""Source-to-graph reconciliation: read one source, compare it with the expected manifest, build the graph.

    uv run python -m medgraph.reconcile                      # source from MEDGRAPH_SOURCE
    uv run python -m medgraph.reconcile --source snowflake   # read-only; SELECT through MEDGRAPH_READER
    uv run python -m medgraph.reconcile --source offline --json

Exit codes: 0 ready, 1 mismatch, 2 unavailable, 3 unverified.

This module only reads. It never loads, repairs or rewrites data: fixing a
mismatch is a separate, explicit operation (``medgraph.load_snowflake``).

Statuses:

- ``ready``: every table matches the expected manifest row for row, and the
  graph built from those rows matches the manifest's graph fingerprint.
- ``mismatch``: the source was read, but its content, its row contract or the
  resulting graph differs from what is expected.
- ``unavailable``: the source could not be read.
- ``unverified``: there is nothing trustworthy to compare with (the expected
  manifest is missing or unreadable, or the source setting is invalid).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from medgraph import manifest as mf

SOURCES = ("snowflake", "offline")
SOURCE_ENV = "MEDGRAPH_SOURCE"
DEFAULT_SOURCE = "snowflake"
READY, MISMATCH, UNAVAILABLE, UNVERIFIED = "ready", "mismatch", "unavailable", "unverified"
EXIT_CODES = {READY: 0, MISMATCH: 1, UNAVAILABLE: 2, UNVERIFIED: 3}
LIST_CAP = 20  # ids listed per table and category in reports

# Content fingerprints of datasets that existed, so a report can name what it found.
KNOWN_DATASETS = {
    "f44400d208c399cc64609beb2aa901a96f9dd44d4d43b995cdfc611a49fab00b": "v0 (seed 42, generator at d7634b9)",
}


class SourceConfigError(ValueError):
    """MEDGRAPH_SOURCE names no known source."""


def configured_source() -> str:
    value = os.environ.get(SOURCE_ENV, "").strip().lower() or DEFAULT_SOURCE
    if value not in SOURCES:
        raise SourceConfigError(f"{SOURCE_ENV} must be one of {', '.join(SOURCES)}")
    return value


def open_connection(source: str, seed: int = mf.DEFAULT_SEED):
    """A connection the repository can query: read-only Snowflake or the offline SQLite copy."""
    if source == "snowflake":
        from medgraph.api import repository

        return repository.open_api_connection()
    if source == "offline":
        from medgraph.offline_db import SnapshotConnection

        return SnapshotConnection(seed)
    raise SourceConfigError(f"unknown source {source!r}")


def read_tables(conn) -> dict[str, list[dict[str, Any]]]:
    """Every table of the row contract, read with explicit columns. SELECT only."""
    from medgraph.api import repository
    from medgraph.load_snowflake import TABLES

    out = {}
    for table, columns in mf.SCHEMA.items():
        cols = ", ".join(c for c, _ in columns)
        order = ", ".join(mf.PRIMARY_KEYS[table])
        out[table] = repository._select(f"SELECT {cols} FROM {TABLES[table]} ORDER BY {order}", conn=conn)
    return out


@dataclass
class Verification:
    status: str
    source: str
    checked_at: str
    reasons: list[str] = field(default_factory=list)
    expected: dict[str, Any] | None = None  # identity summary of the expected manifest
    found_fingerprint: str | None = None
    tables: dict[str, dict[str, Any]] = field(default_factory=dict)
    graph: tuple | None = field(default=None, repr=False)  # (asserted, inferred, proofs) when ready
    # The typed rows the graph was built from, when ready. They passed the content
    # check above, so they carry the same identity as the graph. Never sent to clients.
    dataset: dict[str, list[dict[str, Any]]] | None = field(default=None, repr=False)

    @property
    def ready(self) -> bool:
        return self.status == READY

    def public(self) -> dict[str, Any]:
        """Safe to show: no connection details, credentials or stack traces."""
        found = self.found_fingerprint
        return {
            "status": self.status,
            "source": self.source,
            "checked_at": self.checked_at,
            "dataset": self.expected,
            "found": None if found is None else {"fingerprint": found, "known_as": KNOWN_DATASETS.get(found)},
            "reasons": self.reasons,
        }

    def detail(self) -> dict[str, Any]:
        return {**self.public(), "tables": self.tables}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def compare_content(expected: dict[str, Any], rows: dict[str, list[dict]]) -> tuple[list[str], dict, str | None]:
    """(reasons, per-table detail, found fingerprint) for rows against the expected manifest."""
    try:
        actual = mf.content_identity(rows)
    except mf.SchemaError as exc:
        return [f"row contract violated: {exc}"], {}, None
    reasons, detail = [], {}
    for table, want in expected["content"]["tables"].items():
        got = actual["tables"][table]
        want_rows, got_rows = want["row_digests"], got["row_digests"]
        missing = sorted(set(want_rows) - set(got_rows))
        unexpected = sorted(set(got_rows) - set(want_rows))
        changed = sorted(k for k in set(want_rows) & set(got_rows) if want_rows[k] != got_rows[k])
        match = got["fingerprint"] == want["fingerprint"]
        detail[table] = {
            "expected_rows": want["rows"], "found_rows": got["rows"], "match": match,
            "missing": missing[:LIST_CAP], "unexpected": unexpected[:LIST_CAP], "changed": changed[:LIST_CAP],
            "counts": {"missing": len(missing), "unexpected": len(unexpected), "changed": len(changed)},
        }
        if not match:
            parts = [f"{n} {k}" for k, n in (("missing", len(missing)), ("unexpected", len(unexpected)),
                                               ("changed", len(changed))) if n]
            same_count = " (same row count)" if want["rows"] == got["rows"] else ""
            reasons.append(f"{table}: {', '.join(parts)}{same_count}")
    found = actual["fingerprint"]
    if found != expected["content"]["fingerprint"]:
        name = KNOWN_DATASETS.get(found)
        reasons.insert(0, f"source holds {'dataset ' + name if name else 'an unknown dataset'}, "
                          f"expected {expected['dataset']['version']} "
                          f"({found[:16]} != {expected['content']['fingerprint'][:16]})")
    return reasons, detail, found


def verify(
    source: str | None = None,
    *,
    connect: Callable[[str], Any] | None = None,
    load_manifest: Callable[[], dict | None] = mf.load_expected_manifest,
) -> Verification:
    """Read the source once, reconcile it and, only if it matches, build and check the graph."""
    checked = _now()
    try:
        source = source or configured_source()
    except SourceConfigError as exc:
        return Verification(UNVERIFIED, os.environ.get(SOURCE_ENV, ""), checked, [str(exc)])
    try:
        expected = load_manifest()
    except mf.ManifestError as exc:
        return Verification(UNVERIFIED, source, checked, [f"expected manifest unusable: {exc}"])
    if expected is None:
        return Verification(UNVERIFIED, source, checked, ["expected manifest is missing"])
    summary = mf.identity_summary(expected)

    try:
        conn = (connect or open_connection)(source)
        try:
            rows = read_tables(conn)
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 - any failure to read means unavailable
        # Only the exception type: messages can carry account or host names.
        return Verification(UNAVAILABLE, source, checked, [f"source could not be read ({type(exc).__name__})"],
                            expected=summary)

    reasons, tables, found = compare_content(expected, rows)
    if reasons:
        return Verification(MISMATCH, source, checked, reasons, summary, found, tables)

    ontology = mf.ontology_fingerprint()
    if ontology != expected["ontology"]["fingerprint"]:
        return Verification(MISMATCH, source, checked,
                            ["ontology changed since the expected manifest was written (stale graph)"],
                            summary, found, tables)
    from medgraph.graph.reasoner import REASONER_PROFILE

    if REASONER_PROFILE != expected["reasoning"]["profile"]:
        return Verification(MISMATCH, source, checked,
                            ["reasoner profile changed since the expected manifest was written (stale graph)"],
                            summary, found, tables)
    typed = mf.typed_dataset(rows)
    graph = mf.build_graph(typed)
    identity = mf.graph_identity(*graph)
    if identity["fingerprint"] != expected["reasoning"]["fingerprint"]:
        return Verification(MISMATCH, source, checked,
                            [f"graph built from the source differs from the expected graph "
                             f"({identity['asserted']} stated, {identity['inferred']} inferred; expected "
                             f"{expected['reasoning']['asserted']}, {expected['reasoning']['inferred']})"],
                            summary, found, tables)
    return Verification(READY, source, checked, [], summary, found, tables, graph, typed)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reconcile a source with the expected dataset manifest (read-only).")
    parser.add_argument("--source", choices=SOURCES, default=None, help=f"default: ${SOURCE_ENV} or {DEFAULT_SOURCE}")
    parser.add_argument("--json", action="store_true", help="print the full report as JSON")
    args = parser.parse_args(argv)
    result = verify(args.source)
    if args.json:
        print(json.dumps(result.detail(), indent=1))
    else:
        print(f"source {result.source}: {result.status.upper()}")
        if result.expected:
            print(f"expected {result.expected['id']} {result.expected['version']} "
                  f"fingerprint {result.expected['fingerprint'][:16]}")
        if result.found_fingerprint:
            known = KNOWN_DATASETS.get(result.found_fingerprint)
            print(f"found    fingerprint {result.found_fingerprint[:16]}{' = ' + known if known else ''}")
        for reason in result.reasons:
            print(f"  - {reason}")
        for table, d in result.tables.items():
            print(f"  {table:<26} {d['found_rows']:>4}/{d['expected_rows']:<4} {'ok' if d['match'] else 'DIFFERS'}"
                  + ("" if d["match"] else f"  missing {d['counts']['missing']}, unexpected "
                     f"{d['counts']['unexpected']}, changed {d['counts']['changed']}"))
    return EXIT_CODES[result.status]


if __name__ == "__main__":
    sys.exit(main())
