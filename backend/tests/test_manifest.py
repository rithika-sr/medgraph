"""Dataset identity: canonicalization, fingerprints and the expected manifest (offline)."""

import json
from datetime import date, datetime, timezone

import pytest

from medgraph import manifest as mf
from medgraph.manifest import dataset_fingerprint, expected_manifest, table_fingerprint
from medgraph.offline_db import SnapshotConnection
from medgraph.synthetic_data import generate_dataset

# Pinned so that any change to generated data is a deliberate, reviewed update.
V1_SEED_42_FINGERPRINT = "44b905ca8735498e"


@pytest.fixture(scope="module")
def m42():
    return expected_manifest(42)


def test_manifest_is_deterministic(m42):
    assert expected_manifest(42) == m42


def test_seed_42_fingerprint_is_pinned(m42):
    assert m42["content"]["fingerprint"].startswith(V1_SEED_42_FINGERPRINT)


def test_fingerprint_ignores_row_and_key_order_but_not_values():
    rows = generate_dataset(42)["PARTS"]
    shuffled = [dict(reversed(list(r.items()))) for r in reversed(rows)]
    assert table_fingerprint("PARTS", shuffled) == table_fingerprint("PARTS", rows)
    changed = [dict(r) for r in rows]
    changed[0]["name"] = "Something else"
    assert table_fingerprint("PARTS", changed) != table_fingerprint("PARTS", rows)


def test_manifest_reports_versions_counts_and_substitutions(m42):
    assert (m42["dataset"]["version"], m42["dataset"]["catalog_version"], m42["dataset"]["seed"]) == ("v1", "v1", 42)
    assert m42["counts"]["relationships"] == {"APPLIES_TO": 12, "DEPENDS_ON": 30, "DOCUMENTS": 25, "SUPERSEDES": 7}
    assert m42["counts"]["entities"] == 254
    assert m42["derived_substitutions"] == []  # seed 42 has every authored scenario part
    tables = m42["content"]["tables"]
    assert m42["content"]["fingerprint"] == dataset_fingerprint({t: v["fingerprint"] for t, v in tables.items()})
    assert expected_manifest(7)["derived_substitutions"]  # other seeds use labelled substitutes


def test_manifest_records_ontology_reasoner_graph_and_validation(m42):
    from medgraph.graph.reasoner import REASONER_PROFILE

    assert m42["manifest_format"] == mf.MANIFEST_FORMAT
    assert m42["reasoning"]["profile"] == REASONER_PROFILE
    assert (m42["reasoning"]["asserted"], m42["reasoning"]["inferred"]) == (854, 800)
    assert m42["reasoning"]["by_rule"] == {"R1": 11, "R2": 281, "R3": 508}
    assert len(m42["ontology"]["fingerprint"]) == 64
    assert m42["validation"]["status"] == "passed" and m42["validation"]["violations"] == 0


def test_manifest_has_no_timestamps(m42):
    """Identity must not depend on when it was computed."""
    text = mf.render_manifest(m42)
    for key in ("generated_at", "created_at", "checked_at", "timestamp"):
        assert key not in text


def test_committed_expected_manifest_is_current(m42):
    """data/manifests/medgraph-v1-seed42.json is what the code generates (python -m medgraph.manifest --write)."""
    assert mf.load_expected_manifest() == json.loads(mf.render_manifest(m42))


# --- Canonicalization rules ---------------------------------------------------------


def test_dates_and_timestamps_canonicalize_from_native_or_iso_text():
    assert mf.canonical_value("date", date(2025, 3, 4)) == "2025-03-04"
    assert mf.canonical_value("date", "2025-03-04") == "2025-03-04"
    ts = datetime(2025, 3, 4, 5, 6, 7)
    for value in (ts, "2025-03-04 05:06:07", "2025-03-04T05:06:07"):
        assert mf.canonical_value("timestamp", value) == "2025-03-04 05:06:07"


def test_nulls_are_kept_distinct_from_empty_text():
    assert mf.canonical_value("str", None) is None
    assert mf.canonical_value("str", "") == ""


def test_timezone_aware_timestamps_and_wrong_types_are_rejected():
    with pytest.raises(mf.SchemaError):
        mf.canonical_value("timestamp", datetime(2025, 1, 1, tzinfo=timezone.utc))
    with pytest.raises(mf.SchemaError):
        mf.canonical_value("str", 5)


def test_missing_or_extra_columns_are_rejected():
    row = dict(generate_dataset(42)["DEPARTMENTS"][0])
    with pytest.raises(mf.SchemaError):
        mf.canonical_row("DEPARTMENTS", {**row, "extra": "x"})
    row.pop(next(iter(row)))
    with pytest.raises(mf.SchemaError):
        mf.canonical_row("DEPARTMENTS", row)


def test_duplicate_keys_are_rejected():
    rows = generate_dataset(42)["PARTS"]
    with pytest.raises(mf.SchemaError):
        mf.table_identity("PARTS", rows + rows[:1])


def test_relationship_identity_uses_both_endpoints():
    rel = dict(generate_dataset(42)["ENTITY_RELATIONSHIPS"][0])
    key = mf.row_key("ENTITY_RELATIONSHIPS", rel)
    moved = {**rel, "target_id": "ZZZ-999"}
    assert mf.row_key("ENTITY_RELATIONSHIPS", moved) != key


def test_offline_sqlite_rows_fingerprint_like_the_generator(m42):
    """SQLite returns dates and timestamps as text: canonicalization makes them identical."""
    from medgraph.reconcile import read_tables

    rows = read_tables(SnapshotConnection(42))
    assert mf.content_identity(rows)["fingerprint"] == m42["content"]["fingerprint"]


@pytest.mark.parametrize("seed", [1, 7, 42, 123])
def test_fingerprints_are_deterministic_per_seed_and_differ_across_seeds(seed):
    once = mf.content_identity(generate_dataset(seed))["fingerprint"]
    assert mf.content_identity(generate_dataset(seed))["fingerprint"] == once
    if seed != 42:
        assert once != mf.content_identity(generate_dataset(42))["fingerprint"]
