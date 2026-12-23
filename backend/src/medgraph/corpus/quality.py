"""Measurements for docs/evaluation/CORPUS_QUALITY_REPORT.md.

Descriptive counts only. Nothing here tests a hypothesis or claims that the
corpus is representative of real demand.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from typing import Any

from medgraph.corpus import contract as ct
from medgraph.corpus.build import similarity, stable_rank, trigrams
from medgraph.corpus.validate import validate_corpus

ID = re.compile(r"\b[A-Z]{2,4}-\d{3,4}\b")


def _dist(values: list[Any]) -> dict[str, int]:
    return dict(sorted(Counter(str(v) for v in values).items()))


def measure(corpus: dict[str, Any]) -> dict[str, Any]:
    questions = corpus["questions"]
    ann = {a["question_id"]: a for a in corpus["annotations"]}
    split = {s["question_id"]: s for s in corpus["splits"]}
    part_of = {qid: s["split"] for qid, s in split.items()}
    by_part: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for q in questions:
        by_part[part_of[q["question_id"]]].append(q)
    evaluation = [q for q in questions if part_of[q["question_id"]] in ct.EVALUATION_PARTITIONS]

    out: dict[str, Any] = {}
    norm = Counter(ct.normalize_text(q["text"]) for q in questions)
    out["counts"] = {
        "records": len(questions),
        "by_partition": {p: len(by_part[p]) for p in ct.PARTITIONS},
        "unique_texts": len(norm),
        "repeated_texts_in_demand": sum(n - 1 for n in norm.values() if n > 1),
        "paraphrase_groups": len({q["paraphrase_group_id"] for q in questions}),
        "paraphrase_groups_in_evaluation": len({q["paraphrase_group_id"] for q in evaluation}),
        "leakage_groups": {
            side: len({s["leakage_group_id"] for s in corpus["splits"] if ct.SIDE_OF_PARTITION[s["split"]] == side}) for side in ct.SIDES
        },
        "seed_questions": sum(1 for q in questions if q["provenance"].get("seed_id")),
    }

    def field_dist(field: str) -> dict[str, dict[str, int]]:
        return {p: _dist([ann[q["question_id"]][field] for q in by_part[p]]) for p in ct.PARTITIONS}

    out["intent"] = field_dist("intent_id")
    out["answerability"] = field_dist("answerability")
    out["difficulty"] = field_dist("difficulty")
    out["reasoning_type"] = field_dist("reasoning_type")
    out["behavior"] = field_dist("expected_response_behavior")
    out["generation_method"] = {p: _dist([q["generation_method"] for q in by_part[p]]) for p in ct.PARTITIONS}
    out["systems_in_evaluation"] = _dist([s for q in evaluation for s in ann[q["question_id"]]["system_ids"]] or ["none"])
    out["evaluation_without_system"] = sum(1 for q in evaluation if not ann[q["question_id"]]["system_ids"])
    # Frame form: S catalogue symptom, L everyday wording, P component named, I identifier.
    out["wording_form_in_evaluation"] = _dist(
        [q["provenance"]["frame_id"].split(".")[1][0] if q["provenance"].get("frame_id") else "hand_or_seed" for q in evaluation]
    )
    lengths = {p: [len(q["text"].split()) for q in by_part[p]] for p in ct.PARTITIONS}
    out["words_per_question"] = {
        p: {"min": min(v), "median": statistics.median(v), "max": max(v)} for p, v in lengths.items() if v
    }

    # Evidence and hard negatives
    def evidence_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
        kinds: Counter[str] = Counter()
        sections = 0
        with_required = with_negative = 0
        reasons: Counter[str] = Counter()
        sets = []
        for q in rows:
            a = ann[q["question_id"]]
            refs = [r for g in a["required_evidence"] for r in g]
            sets.append(len(a["required_evidence"]))
            with_required += bool(refs)
            with_negative += bool(a["hard_negatives"])
            for r in refs:
                kinds[r.split(":")[0]] += 1
                sections += "#" in r
            for n in a["hard_negatives"]:
                reasons[n["reason"]] += 1
        answerable = [q for q in rows if ann[q["question_id"]]["answerability"] in ct.NEEDS_REQUIRED_EVIDENCE]
        return {
            "questions": len(rows),
            "with_required_evidence": with_required,
            "required_sets_per_answerable_question": round(statistics.mean(len(ann[q["question_id"]]["required_evidence"]) for q in answerable), 2)
            if answerable
            else 0,
            "required_refs_by_kind": dict(sorted(kinds.items())),
            "required_refs_at_section_level": sections,
            "with_hard_negatives": with_negative,
            "hard_negatives_by_reason": dict(sorted(reasons.items())),
        }

    out["evidence"] = {p: evidence_stats(by_part[p]) for p in ct.PARTITIONS}
    out["claims_by_type_in_evaluation"] = _dist([c["claim_type"] for q in evaluation for c in ann[q["question_id"]]["expected_structured_claims"]])
    out["annotation_provenance"] = {
        part: _dist([ann[q["question_id"]]["annotation_provenance"][part] for q in evaluation])
        for part in ("answerability", "evidence", "claims", "hard_negatives")
    }
    out["annotation_status"] = _dist([a["annotation_status"] for a in corpus["annotations"]])

    # Duplicates and leakage
    grams = {q["question_id"]: trigrams(q["text"]) for q in questions}
    side = {qid: ct.SIDE_OF_PARTITION[p] for qid, p in part_of.items()}
    test = [q for q in questions if side[q["question_id"]] == "test"]
    open_ = [q for q in questions if side[q["question_id"]] == "open"]
    thresholds = (0.7, 0.85, 0.95)
    cross = {t: 0 for t in thresholds}
    cross_same_entity = 0
    max_cross = 0.0
    for a in test:
        ea = set(ID.findall(a["text"])) | set(ann[a["question_id"]]["component_ids"])
        for b in open_:
            s = similarity(grams[a["question_id"]], grams[b["question_id"]])
            max_cross = max(max_cross, s)
            for t in thresholds:
                cross[t] += s >= t
            if s >= corpus["config"]["near_duplicate_threshold"] and ea & (set(ID.findall(b["text"])) | set(ann[b["question_id"]]["component_ids"])):
                cross_same_entity += 1
    within_group = []
    groups: dict[str, list[str]] = defaultdict(list)
    for q in evaluation:
        groups[q["paraphrase_group_id"]].append(q["question_id"])
    for ids in groups.values():
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                within_group.append(similarity(grams[ids[i]], grams[ids[j]]))
    masked = Counter(ID.sub("<ID>", q["text"]) for q in evaluation)
    frames = Counter(q["provenance"].get("frame_id") or "none" for q in evaluation)
    open_required = {r for q in open_ for g in ann[q["question_id"]]["required_evidence"] for r in g}
    test_required = [q for q in test if ann[q["question_id"]]["required_evidence"]]
    shared_answer = sum(1 for q in test_required if {r for g in ann[q["question_id"]]["required_evidence"] for r in g} & open_required)
    out["duplicates_and_leakage"] = {
        "exact_duplicate_texts_across_partitions": sum(
            1 for key in norm if len({part_of[q["question_id"]] for q in questions if ct.normalize_text(q["text"]) == key}) > 1
        ),
        "cross_side_pairs_at_or_above": {str(t): n for t, n in cross.items()},
        "cross_side_pairs_same_entity_at_threshold": cross_same_entity,
        "cross_side_max_similarity": round(max_cross, 3),
        "within_paraphrase_group_similarity": {
            "pairs": len(within_group),
            "median": round(statistics.median(within_group), 3) if within_group else None,
            "max": round(max(within_group), 3) if within_group else None,
        },
        "evaluation_texts_sharing_identifier_masked_form": sum(n for n in masked.values() if n > 1),
        "distinct_frames_in_evaluation": len(frames),
        "top_frames_in_evaluation": dict(frames.most_common(8)),
        "test_questions_with_required_evidence": len(test_required),
        "test_questions_sharing_required_evidence_with_open_side": shared_answer,
        "paraphrase_groups_crossing_sides": sum(
            1 for ids in groups.values() if len({side[i] for i in ids}) > 1
        ),
    }

    # Demand
    demand = by_part["demand"]
    if demand:
        sessions = Counter(q["session_id"] for q in demand)
        need_counts = Counter(q["paraphrase_group_id"] for q in demand)
        top10 = sum(n for _, n in need_counts.most_common(10))
        emerging = set(corpus["manifest"].get("emerging_paraphrase_groups", []))
        out["demand"] = {
            "records": len(demand),
            "sessions": len(sessions),
            "records_per_session": _dist(list(sessions.values())),
            "paraphrase_groups": len(need_counts),
            "top_10_groups_share": round(top10 / len(demand), 3),
            "groups_asked_once": sum(1 for n in need_counts.values() if n == 1),
            "answerability": out["answerability"]["demand"],
            "first_asked": min(q["asked_at"] for q in demand),
            "last_asked": max(q["asked_at"] for q in demand),
            "emerging_groups": len(emerging),
            "emerging_records": sum(1 for q in demand if q["paraphrase_group_id"] in emerging),
            "earliest_emerging_record": min((q["asked_at"] for q in demand if q["paraphrase_group_id"] in emerging), default=None),
            "records_by_month": _dist([q["asked_at"][:7] for q in demand]),
        }

    out["validation_violations"] = len(validate_corpus(corpus))

    # Examples: the first question by a fixed hash in each partition and answerability
    examples = []
    for p in ct.PARTITIONS:
        seen = set()
        for q in sorted(by_part[p], key=lambda q: stable_rank("example", q["question_id"])):
            key = ann[q["question_id"]]["answerability"]
            if key in seen:
                continue
            seen.add(key)
            a = ann[q["question_id"]]
            examples.append(
                {
                    "partition": p,
                    "question_id": q["question_id"],
                    "text": q["text"],
                    "intent_id": a["intent_id"],
                    "answerability": key,
                    "required_evidence": a["required_evidence"],
                    "hard_negatives": [n["ref"] for n in a["hard_negatives"]],
                    "reference_answer": a["reference_answer"],
                }
            )
    out["examples"] = examples
    return out
