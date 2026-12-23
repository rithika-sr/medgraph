"""Question corpus (Mission 03): validity, reproducibility, freeze, isolation."""

from __future__ import annotations

import copy
import json
import re
from functools import cache
from pathlib import Path

import pytest

from corpus_fixtures import FIXTURES
from medgraph.corpus import contract as ct
from medgraph.corpus.build import reproduction_differences
from medgraph.corpus.kb import dataset_identity, load_kb
from medgraph.corpus.validate import RULES, validate_corpus

DATASET_V1_FINGERPRINT = "44b905ca8735498e82c74f5d047923f5e985c030bf9fc93caf4a6fb6277be5ff"


@cache
def _corpus() -> dict:
    return ct.load_corpus()


def corpus() -> dict:
    return copy.deepcopy(_corpus())


def test_corpus_files_pass_every_rule():
    violations = validate_corpus(corpus())
    assert violations == [], violations[:5]


def test_corpus_reproduces_byte_for_byte():
    assert reproduction_differences() == []


def test_rule_list_has_24_rules():
    assert sorted(RULES) == [f"QC-{i:02d}" for i in range(1, 25)]


@pytest.mark.parametrize("name", sorted(FIXTURES))
def test_invalid_fixture_is_caught(name):
    mutate, primary = FIXTURES[name]
    broken = corpus()
    mutate(broken)
    fired = {v.rule for v in validate_corpus(broken, load_kb())}
    assert primary in fired, f"{name}: expected {primary}, got {sorted(fired)}"


def test_missing_field_is_caught():
    broken = corpus()
    del broken["annotations"][0]["answerability"]
    fired = {v.rule for v in validate_corpus(broken)}
    assert "QC-01" in fired


def test_corpus_is_bound_to_dataset_v1_and_does_not_change_it():
    manifest = corpus()["manifest"]
    assert manifest["dataset"]["content_fingerprint"] == DATASET_V1_FINGERPRINT
    assert dataset_identity()["content_fingerprint"] == DATASET_V1_FINGERPRINT
    assert manifest["dataset"]["dataset_version"] == "v1"


def test_manifest_identity_has_no_timestamps():
    text = json.dumps(corpus()["manifest"])
    assert not re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", text.replace(corpus()["config"]["demand"]["window_start"], ""))


def test_no_model_calls_recorded():
    data = corpus()
    assert data["manifest"]["generation"]["model_calls"] == 0
    assert all(q["provenance"]["model_calls"] == 0 for q in data["questions"])


def test_leakage_groups_stay_on_one_side():
    sides: dict[str, set[str]] = {}
    for row in corpus()["splits"]:
        sides.setdefault(row["leakage_group_id"], set()).add(ct.SIDE_OF_PARTITION[row["split"]])
    assert all(len(s) == 1 for s in sides.values())


def test_all_four_partitions_are_populated():
    counts = corpus()["manifest"]["counts"]["by_partition"]
    assert all(counts[p] > 0 for p in ct.PARTITIONS)


def test_no_annotation_is_claimed_as_human_reviewed():
    data = corpus()
    assert data["review_log"] == []
    assert {a["annotation_status"] for a in data["annotations"]} == {"awaiting_review"}


def test_generator_never_reads_the_clock():
    source = "\n".join(p.read_text() for p in Path(ct.__file__).parent.glob("*.py"))
    for call in ("datetime.now", "date.today", "time.time(", "utcnow"):
        assert call not in source


def test_answer_keys_stay_out_of_the_static_snapshot():
    snapshot = ct.REPO_ROOT / "web" / "public" / "snapshot"
    if not snapshot.exists():
        pytest.skip("no static snapshot in this checkout")
    blob = "\n".join(p.read_text(encoding="utf-8") for p in snapshot.rglob("*.json"))
    assert "QC-0" not in blob and "PG-" not in blob and "LG-" not in blob
    folded = ct.normalize_text(blob)
    data = corpus()
    split = {s["question_id"]: s["split"] for s in data["splits"]}
    public = [q for q in data["questions"] if ct.normalize_text(q["text"]) in folded]
    # Public demo prompts may coincide with development questions, never with test-side ones.
    assert all(split[q["question_id"]] in ("dev", "demand") for q in public), [(q["question_id"], split[q["question_id"]]) for q in public]


def test_runtime_code_does_not_read_the_corpus():
    src = ct.REPO_ROOT / "backend" / "src" / "medgraph"
    for path in list((src / "api").rglob("*.py")) + list((src / "agent").rglob("*.py")) + [src / "snapshot.py"]:
        text = path.read_text(encoding="utf-8")
        assert "data/questions" not in text and "medgraph.corpus" not in text, path


def test_seed_paraphrase_families_stay_on_one_side():
    """ROADMAP Mission 03: each Mission 01 family_id stays in one split."""
    from medgraph.corpus.needs import SEED_FILE

    family = {s["id"]: s["family_id"] for s in json.loads(SEED_FILE.read_text(encoding="utf-8"))["questions"]}
    data = corpus()
    split = {s["question_id"]: s["split"] for s in data["splits"]}
    sides: dict[str, set[str]] = {}
    for q in data["questions"]:
        seed = q["provenance"]["seed_id"]
        if seed:
            sides.setdefault(family[seed], set()).add(ct.SIDE_OF_PARTITION[split[q["question_id"]]])
    assert len(sides) == 22
    assert all(len(s) == 1 for s in sides.values())
