"""Invalid question-corpus fixtures.

Each fixture copies the valid corpus and breaks one thing. ``primary`` is the
rule that must fire. Other rules may fire too (most edits also change a frozen
fingerprint, so QC-19 often joins in); the test only requires the primary one.
"""

from __future__ import annotations

import copy
from typing import Any, Callable


def _by_split(corpus: dict[str, Any], split: str) -> list[str]:
    return [s["question_id"] for s in corpus["splits"] if s["split"] == split]


def _ann(corpus: dict[str, Any], qid: str) -> dict[str, Any]:
    return next(a for a in corpus["annotations"] if a["question_id"] == qid)


def _q(corpus: dict[str, Any], qid: str) -> dict[str, Any]:
    return next(q for q in corpus["questions"] if q["question_id"] == qid)


def _first(corpus: dict[str, Any], **match: Any) -> dict[str, Any]:
    for a in corpus["annotations"]:
        if all(a.get(k) == v for k, v in match.items()):
            return a
    raise LookupError(match)


def duplicate_ids(c):
    c["questions"][1]["question_id"] = c["questions"][0]["question_id"]


def invalid_intent(c):
    c["annotations"][0]["intent_id"] = "INT-99"


def missing_evidence(c):
    _first(c, answerability="answerable")["required_evidence"] = []


def wrong_article_version(c):
    ann = next(a for a in c["annotations"] if a["intent_id"] == "INT-01" and any("doc:KA-025" in r for g in a["required_evidence"] for r in g))
    ann["required_evidence"] = [["doc:KA-001#Resolution"]]
    ann["relevance"] = {"doc:KA-001#Resolution": 3}


def contradictory_answerability(c):
    _first(c, answerability="answerable")["expected_response_behavior"] = "state_no_documentation"


def unanswerable_with_answer(c):
    ann = _first(c, answerability="unanswerable_knowledge_gap")
    ann["required_evidence"] = [["doc:KA-025"]]


def invalid_scenario(c):
    next(q for q in c["questions"] if q["scenario_id"])["scenario_id"] = "SC-99"


def paraphrase_leakage(c):
    qid = _by_split(c, "dev")[0]
    next(s for s in c["splits"] if s["question_id"] == qid)["split"] = "heldout"


def modified_frozen_record(c):
    qid = _by_split(c, "heldout")[0]
    _q(c, qid)["text"] += " Please."


def wrong_benchmark_fingerprint(c):
    c["manifest"]["fingerprints"]["benchmark"] = "0" * 64


def incompatible_dataset_version(c):
    c["manifest"]["dataset"]["dataset_version"] = "v0"
    c["manifest"]["dataset"]["content_fingerprint"] = "f44400d2" + "0" * 56


def record_dataset_version(c):
    c["questions"][0]["dataset_version"] = "v2"


def answer_key_in_question(c):
    c["questions"][0]["answerability"] = "answerable"


def hard_negative_also_relevant(c):
    ann = next(a for a in c["annotations"] if a["required_evidence"] and a["hard_negatives"])
    ann["hard_negatives"][0]["ref"] = ann["required_evidence"][0][0]


def duplicate_hard_negative(c):
    ann = next(a for a in c["annotations"] if a["hard_negatives"])
    ann["hard_negatives"].append(dict(ann["hard_negatives"][0]))


def unknown_evidence(c):
    ann = _first(c, answerability="answerable")
    ann["acceptable_evidence"].append("doc:KA-099")
    ann["relevance"]["doc:KA-099"] = 2


def claim_outside_evidence(c):
    ann = next(a for a in c["annotations"] if any(cl["claim_type"] == "document_statement" for cl in a["expected_structured_claims"]))
    claim = next(cl for cl in ann["expected_structured_claims"] if cl["claim_type"] == "document_statement")
    claim["evidence_reference"] = "doc:KA-002"


def reviewed_without_log(c):
    c["annotations"][0]["annotation_status"] = "reviewed"
    c["annotations"][0]["annotation_provenance"]["evidence"] = "human_reviewed"


def demand_without_session(c):
    _q(c, _by_split(c, "demand")[0])["session_id"] = None


def eval_with_timestamp(c):
    _q(c, _by_split(c, "dev")[0])["asked_at"] = "2026-07-01T10:00:00"


def missing_seed(c):
    q = next(q for q in c["questions"] if q["provenance"]["seed_id"] == "Q-024")
    q["provenance"]["seed_id"] = None


def orphan_annotation(c):
    extra = copy.deepcopy(c["annotations"][0])
    extra["question_id"] = "QC-99999"
    c["annotations"].append(extra)


def duplicate_text_across_partitions(c):
    dev, held = _by_split(c, "dev")[0], _by_split(c, "heldout")[0]
    _q(c, held)["text"] = _q(c, dev)["text"]


def unknown_component(c):
    next(a for a in c["annotations"] if a["component_ids"])["component_ids"].append("PART-0999")


def relevance_mismatch(c):
    ann = next(a for a in c["annotations"] if a["required_evidence"])
    ann["relevance"][ann["required_evidence"][0][0]] = 1


def inconsistent_paraphrase_group(c):
    groups: dict[str, list[str]] = {}
    for q in c["questions"]:
        groups.setdefault(q["paraphrase_group_id"], []).append(q["question_id"])
    qid = next(ids for ids in groups.values() if len(ids) > 1)[0]
    _ann(c, qid)["reference_answer"] = "Something else."


def split_benchmark_version(c):
    c["splits"][0]["benchmark_version"] = "bench-v0"


def near_duplicate_across_sides(c):
    held = next(a for a in c["annotations"] if a["question_id"] in set(_by_split(c, "heldout")) and a["component_ids"])
    dev = next(a for a in c["annotations"] if a["question_id"] in set(_by_split(c, "dev")) and a["component_ids"])
    dev["component_ids"] = list(held["component_ids"])
    _q(c, dev["question_id"])["text"] = _q(c, held["question_id"])["text"] + " Thanks"


FIXTURES: dict[str, tuple[Callable[[dict[str, Any]], None], str]] = {
    "duplicate_ids": (duplicate_ids, "QC-02"),
    "invalid_intent": (invalid_intent, "QC-05"),
    "missing_evidence": (missing_evidence, "QC-07"),
    "wrong_article_version": (wrong_article_version, "QC-09"),
    "contradictory_answerability": (contradictory_answerability, "QC-06"),
    "unanswerable_with_answer": (unanswerable_with_answer, "QC-07"),
    "invalid_scenario": (invalid_scenario, "QC-13"),
    "paraphrase_leakage": (paraphrase_leakage, "QC-16"),
    "modified_frozen_record": (modified_frozen_record, "QC-19"),
    "wrong_benchmark_fingerprint": (wrong_benchmark_fingerprint, "QC-19"),
    "incompatible_dataset_version": (incompatible_dataset_version, "QC-18"),
    "record_dataset_version": (record_dataset_version, "QC-18"),
    "answer_key_in_question": (answer_key_in_question, "QC-22"),
    "hard_negative_also_relevant": (hard_negative_also_relevant, "QC-10"),
    "duplicate_hard_negative": (duplicate_hard_negative, "QC-10"),
    "unknown_evidence": (unknown_evidence, "QC-08"),
    "claim_outside_evidence": (claim_outside_evidence, "QC-11"),
    "reviewed_without_log": (reviewed_without_log, "QC-21"),
    "demand_without_session": (demand_without_session, "QC-17"),
    "eval_with_timestamp": (eval_with_timestamp, "QC-17"),
    "missing_seed": (missing_seed, "QC-24"),
    "orphan_annotation": (orphan_annotation, "QC-04"),
    "duplicate_text_across_partitions": (duplicate_text_across_partitions, "QC-03"),
    "unknown_component": (unknown_component, "QC-14"),
    "relevance_mismatch": (relevance_mismatch, "QC-12"),
    "inconsistent_paraphrase_group": (inconsistent_paraphrase_group, "QC-15"),
    "split_benchmark_version": (split_benchmark_version, "QC-23"),
    "near_duplicate_across_sides": (near_duplicate_across_sides, "QC-20"),
}
