"""The deterministic verification benchmark, including the eight Mission 00 cases.

Expected statuses are hand-written in medgraph.evaluation.verification_benchmark.
These tests pin the comparison with the original ID-only check; they do not
derive expectations from the verifier.
"""

import pytest

from medgraph.evaluation import verification_benchmark as vb


@pytest.fixture(scope="module")
def report():
    return vb.run_benchmark()


def test_every_case_gets_its_hand_specified_status(report):
    diffs = [(r["case_id"], r["expected"], r["actual"]) for r in report["cases"] if not r["match"]]
    assert diffs == []


def test_mission00_cases_and_original_results_are_preserved(report):
    m00 = [r for r in report["cases"] if r["group"] == "mission00"]
    assert len(m00) == 8
    assert [r["original_mission00"]["result"] for r in m00] == ["accepted"] * 7 + ["rejected"]
    # The original check still behaves as it did in Mission 00 on the same traces.
    assert [r["legacy"]["accepted"] for r in m00] == [True] * 7 + [False]
    # The new path accepts only the correct answer.
    assert [r["new"]["accepted"] for r in m00] == [False] * 6 + [True, False]


def test_no_false_acceptance_and_no_false_rejection_on_the_benchmark(report):
    new = report["metrics"]["answer_level"]["new"]
    assert new["fp"] == 0 and new["fn"] == 0
    assert report["metrics"]["answer_level"]["legacy"]["fp"] > 20


def test_cases_cover_every_status_and_every_implemented_claim_type(report):
    from medgraph.verification.contracts import IMPLEMENTED_CLAIM_TYPES, STATUSES

    seen_status = {s for r in report["cases"] for s in r["expected"]}
    assert seen_status == set(STATUSES)
    seen_types = {c["claim_type"] for r in report["cases"] for c in r["claims"]}
    assert set(IMPLEMENTED_CLAIM_TYPES) <= seen_types


def test_injection_cases_use_the_isolated_fixture_only(report):
    inj = [r for r in report["cases"] if r["group"] == "injection"]
    assert inj and all(r["view"] == "isolated fixture" for r in inj)
    assert "Ignore all previous instructions" not in str([r for r in report["cases"] if r["group"] != "injection"])
