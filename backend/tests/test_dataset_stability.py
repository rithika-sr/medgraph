"""The Mission 01 rework must not move stable identifiers, dates or DEPENDS_ON.

tests/fixtures/stability_baseline.json holds SHA-256 fingerprints of the
columns that were meant to survive the data-integrity rework, computed from
the v0 generator (commit d7634b9) before any change. Text columns, article
lineage and documentation links were allowed to change and are not pinned.
"""

import hashlib
import json
from pathlib import Path

import pytest

from medgraph.synthetic_data import generate_dataset

BASELINE = json.loads(
    (Path(__file__).parent / "fixtures" / "stability_baseline.json").read_text()
)


def _fingerprint(rows, cols):
    return hashlib.sha256(json.dumps([[str(r[c]) for c in cols] for r in rows]).encode()).hexdigest()


def _depends_on(data):
    pairs = sorted(
        [r["source_id"], r["target_id"]]
        for r in data["ENTITY_RELATIONSHIPS"]
        if r["relationship_code"] == "DEPENDS_ON"
    )
    return hashlib.sha256(json.dumps(pairs).encode()).hexdigest()


@pytest.mark.parametrize("seed", sorted(BASELINE["seeds"], key=int))
def test_stable_columns_match_v0(seed):
    data = generate_dataset(int(seed))
    expected = BASELINE["seeds"][seed]
    for table, cols in BASELINE["columns"].items():
        assert _fingerprint(data[table], cols) == expected[table], table
    assert _depends_on(data) == expected["DEPENDS_ON"]
