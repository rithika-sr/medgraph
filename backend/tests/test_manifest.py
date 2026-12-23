"""Dataset manifest and fingerprint (offline)."""

from medgraph.manifest import dataset_fingerprint, dataset_manifest, table_fingerprint
from medgraph.synthetic_data import generate_dataset

# Pinned so that any change to generated data is a deliberate, reviewed update.
V1_SEED_42_FINGERPRINT = "44b905ca8735498e"


def test_manifest_is_deterministic():
    assert dataset_manifest(42) == dataset_manifest(42)


def test_seed_42_fingerprint_is_pinned():
    assert dataset_manifest(42)["fingerprint"].startswith(V1_SEED_42_FINGERPRINT)


def test_fingerprint_ignores_row_and_key_order_but_not_values():
    rows = generate_dataset(42)["PARTS"]
    shuffled = [dict(reversed(list(r.items()))) for r in reversed(rows)]
    assert table_fingerprint(shuffled) == table_fingerprint(rows)
    changed = [dict(r) for r in rows]
    changed[0]["name"] = "Something else"
    assert table_fingerprint(changed) != table_fingerprint(rows)


def test_manifest_reports_versions_counts_and_substitutions():
    m = dataset_manifest(42)
    assert (m["dataset_version"], m["catalog_version"], m["seed"]) == ("v1", "v1", 42)
    assert m["edges"] == {"APPLIES_TO": 12, "DEPENDS_ON": 30, "DOCUMENTS": 25, "SUPERSEDES": 7}
    assert m["derived_substitutions"] == []  # seed 42 has every authored scenario part
    assert m["fingerprint"] == dataset_fingerprint(m["tables"])
    assert dataset_manifest(7)["derived_substitutions"]  # other seeds use labelled substitutes
