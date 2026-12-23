"""Tests for the independent dataset validator (medgraph.validation)."""

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from medgraph import scenarios as sc
from medgraph.synthetic_data import generate_dataset
from medgraph.validation import (
    CONSISTENCY_RULES,
    load_ground_truth,
    main,
    validate_dataset,
)

sys.path.insert(0, str(Path(__file__).parent))
from validation_fixtures import FIXTURES  # noqa: E402

ALL_RULES = {"S-01", "S-02", "G-01", "G-02", "G-03", "G-04", "I-01"} | {
    f"C-{i:02d}" for i in range(1, len(CONSISTENCY_RULES) + 1)
}


@pytest.fixture(scope="module")
def base():
    return generate_dataset(42)


@pytest.fixture(scope="module")
def ground_truth():
    return load_ground_truth()


def test_seed_42_passes_every_rule(base, ground_truth):
    assert validate_dataset(base, ground_truth=ground_truth) == []


@pytest.mark.parametrize("seed", range(50))
def test_catalog_rules_hold_for_many_seeds(seed):
    # Ground truth is authored for seed 42 only; catalog rules apply to every seed.
    violations = validate_dataset(generate_dataset(seed), inference=False)
    assert violations == [], [str(v) for v in violations]


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda f: f.name)
def test_invalid_fixture_is_caught(base, ground_truth, fixture):
    data, key, questions = copy.deepcopy(base), *copy.deepcopy(ground_truth)
    fixture.mutate(data, key, questions)
    fired = {v.rule for v in validate_dataset(data, ground_truth=(key, questions))}
    assert fixture.primary in fired
    assert fired == fixture.fires


def test_every_rule_is_exercised_by_a_fixture():
    assert set().union(*(f.fires for f in FIXTURES)) == ALL_RULES
    assert len(CONSISTENCY_RULES) == 14


def test_cli_reports_clean_seed(capsys):
    assert main(["--seed", "42"]) == 0
    assert "seed 42: 0 violations" in capsys.readouterr().out


def _dataset_digest(seed: int, hashseed: str) -> str:
    code = (
        "import json,hashlib;from medgraph.synthetic_data import generate_dataset;"
        f"print(hashlib.sha256(json.dumps(generate_dataset({seed}),sort_keys=True,default=str)"
        ".encode()).hexdigest())"
    )
    env = {**os.environ, "PYTHONHASHSEED": hashseed}
    return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True,
                          text=True, check=True).stdout.strip()


@pytest.mark.parametrize("seed", [42, 7])
def test_generation_is_independent_of_hash_randomization(seed):
    assert _dataset_digest(seed, "0") == _dataset_digest(seed, "12345")


# --- Answer key and question corpus ---------------------------------------------


def test_answer_key_is_authored_and_versioned(ground_truth):
    key, questions = ground_truth
    for doc in (key, questions):
        assert doc["version"] == "v1" and doc["catalog_version"] == sc.CATALOG_VERSION
        assert doc["seed"] == 42
        assert doc["provenance"]["method"] == "authored"


def test_question_corpus_covers_every_evidence_case(ground_truth):
    _, questions = ground_truth
    cases = {q["evidence_case"] for q in questions["questions"]}
    assert cases == set(questions["labels"]["evidence_case"])
    answerability = {q["answerability"] for q in questions["questions"]}
    assert answerability == set(questions["labels"]["answerability"])


def test_paraphrase_families_share_scenario_and_expected_evidence(ground_truth):
    _, questions = ground_truth
    families = {}
    for q in questions["questions"]:
        families.setdefault(q["family_id"], []).append(q)
    assert any(len(qs) > 1 for qs in families.values())
    for qs in families.values():
        assert len({q["scenario_id"] for q in qs}) == 1
        assert len({tuple(q["expected_evidence"]["exact"]) for q in qs}) == 1


# --- Catalog sanity -------------------------------------------------------------------


def test_every_pool_part_has_a_failure_mode():
    from medgraph.synthetic_data import SYSTEM_TYPES

    for model, pool, symptoms in SYSTEM_TYPES:
        for part in pool:
            assert sc.failure_modes_for(model, part), (model, part)
        for symptom in symptoms:
            assert sc.failure_mode_for_symptom(model, symptom), (model, symptom)


def test_failure_mode_codes_unique_and_article_plan_complete():
    assert len(sc.FAILURE_MODE_BY_CODE) == len(sc.FAILURE_MODES)
    planned = {}
    for code, version in sc.ARTICLE_PLAN:
        assert version == planned.get(code, 0) + 1, "versions must be planned in order"
        planned[code] = version
    assert planned == {s.code: len(s.versions) for s in sc.SCENARIOS}
    gap_models = set(sc.GAP_SYSTEM_MODELS)
    assert not {sc.FAILURE_MODE_BY_CODE[s.failure_mode].model for s in sc.SCENARIOS} & gap_models
