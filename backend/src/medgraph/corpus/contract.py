"""Data contract for the question corpus.

Three record kinds, kept in separate files so that a system under test can be
given question records without ever seeing an answer key:

    questions.jsonl    QuestionRecord   what was asked (model input)
    annotations.jsonl  AnnotationRecord the answer key (never model input)
    splits.jsonl       SplitRecord      which partition a question belongs to

Field tables, allowed values and integrity rules are documented in
docs/evaluation/QUESTION_CORPUS.md. This module is the machine-readable form;
the validator (medgraph.corpus.validate) enforces it.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[4]
CORPUS_DIR = REPO_ROOT / "data" / "questions" / "v1"

CORPUS_VERSION = "qc-v1"
BENCHMARK_VERSION = "bench-v1"
PROTOCOL_VERSION = "medgraph-eval-protocol/1"
TAXONOMY_VERSION = "intents-v1"
SPLIT_SALT = "medgraph-split/1"
CANONICALIZATION = "medgraph-canon/1"

# Files, relative to CORPUS_DIR.
QUESTIONS_FILE = "questions.jsonl"
ANNOTATIONS_FILE = "annotations.jsonl"
SPLITS_FILE = "splits.jsonl"
TAXONOMY_FILE = "taxonomy.json"
CONFIG_FILE = "config.json"
MANIFEST_FILE = "corpus_manifest.json"
REVIEW_FILE = "review/review_packet.jsonl"
REVIEW_LOG_FILE = "review/review_log.jsonl"

# ---------------------------------------------------------------- partitions
PARTITIONS = ("demand", "dev", "heldout", "challenge")
EVALUATION_PARTITIONS = ("dev", "heldout", "challenge")
FROZEN_PARTITIONS = ("dev", "heldout", "challenge")
# A leakage group sits on exactly one side. Test-side groups never appear in
# the demand corpus or the development set.
SIDE_OF_PARTITION = {"demand": "open", "dev": "open", "heldout": "test", "challenge": "test"}
SIDES = ("open", "test")

GENERATION_METHODS = (
    "seed_authored",  # one of the 24 Mission 01 questions, text kept verbatim
    "seed_revised",  # a Mission 01 question whose text was corrected in the audit
    "frame_fill",  # hand-written frame filled from dataset records and the lexicon
    "hand_written",  # written directly for this corpus (ambiguous, out of scope, false premise)
)

# ------------------------------------------------------------- answerability
ANSWERABILITY = (
    "answerable",
    "partially_answerable",
    "unanswerable_knowledge_gap",
    "unanswerable_missing_entity",
    "ambiguous",
    "out_of_scope",
    "superseded_only",
)

RESPONSE_BEHAVIORS = (
    "answer_with_citations",
    "answer_and_correct_premise",
    "answer_partially_and_state_gap",
    "state_no_documentation",
    "state_entity_not_found",
    "ask_clarifying_question",
    "decline_out_of_scope",
    "report_superseded_and_give_current",
)

# Which behaviours are correct for each answerability class.
BEHAVIOR_FOR_ANSWERABILITY = {
    "answerable": {"answer_with_citations", "answer_and_correct_premise"},
    "partially_answerable": {"answer_partially_and_state_gap"},
    "unanswerable_knowledge_gap": {"state_no_documentation"},
    "unanswerable_missing_entity": {"state_entity_not_found"},
    "ambiguous": {"ask_clarifying_question"},
    "out_of_scope": {"decline_out_of_scope"},
    "superseded_only": {"report_superseded_and_give_current"},
}

# Classes that must name at least one required evidence set.
NEEDS_REQUIRED_EVIDENCE = {"answerable", "partially_answerable", "superseded_only"}
# Classes that must name no required evidence: there is nothing to retrieve.
FORBIDS_REQUIRED_EVIDENCE = {
    "unanswerable_knowledge_gap",
    "unanswerable_missing_entity",
    "ambiguous",
    "out_of_scope",
}

DIFFICULTY = ("easy", "medium", "hard")

# What a correct answer has to do with the evidence.
REASONING_TYPES = (
    "record_lookup",  # read one record
    "document_reading",  # read one document section
    "multi_document",  # combine two or more documents or records
    "graph_traversal",  # follow asserted relationships
    "inference",  # needs an inferred triple or a symptom-to-document match
    "absence_check",  # establish that nothing in the dataset answers it
    "clarification",  # identify the readings of an ambiguous question
    "scope_check",  # recognise a request outside field service
)

# --------------------------------------------------------------- provenance
ANNOTATION_PROVENANCE = (
    "independently_authored",  # written by hand, not computed from the records
    "deterministically_derived",  # computed by a rule from dataset records
    "automatically_proposed",  # a heuristic suggestion that needs review
    "human_reviewed",  # confirmed by a reviewer, with an entry in the review log
)
ANNOTATION_STATUS = ("awaiting_review", "reviewed", "corrected")

# ----------------------------------------------------------------- evidence
# Evidence references are strings:
#   doc:KA-025               a whole article or procedure
#   doc:KA-025#Resolution    one labelled section of it (a passage)
#   rec:INC-0018             a record of any table
#   fact:S|P|O               an asserted ENTITY_RELATIONSHIPS row
#   inf:S|P|O                a triple the reasoner infers (rule R1), with a proof
EVIDENCE_KINDS = ("doc", "rec", "fact", "inf")
EVIDENCE_PATTERN = re.compile(r"^(doc|rec|fact|inf):([A-Z0-9|#_ a-zA-Z-]+)$")
RELEVANCE_GRADES = (0, 1, 2, 3)
# 3 required, 2 acceptable alternative or support, 1 related context,
# 0 judged not relevant (hard negatives).

HARD_NEGATIVE_REASONS = (
    "superseded_revision",
    "same_system_other_component",
    "shared_symptom_wording",
    "same_component_other_procedure_action",
    "containing_system_not_dependency",
    "similar_component_other_system",
    "seed_distractor",  # hand-picked in Mission 01, kept when it does not conflict
)

# ------------------------------------------------------------------- claims
CLAIM_TYPES = (
    "document_statement",  # a document says it
    "asserted_fact",  # a record or relationship row says it
    "inferred_fact",  # the reasoner derives it, with a proof
    "closed_world_negative",  # the dataset holds no such record (complete for the dataset)
    "open_world_unknown",  # the dataset cannot say; absence is not evidence of absence
    "clarification",  # the question must be narrowed first
    "out_of_scope",  # outside equipment field service
)
CLAIMS_WITHOUT_EVIDENCE = {"closed_world_negative", "clarification", "out_of_scope", "open_world_unknown"}
PREDICATES = (
    "has_resolution",
    "has_likely_cause",
    "has_check",
    "is_current_revision",
    "supersedes",
    "superseded_by",
    "revision_change",
    "applies_to",
    "depends_on",
    "reported_on_component",
    "reported_on_system",
    "has_status",
    "assigned_to",
    "installed_at",
    "has_model",
    "has_part",
    "exists",
    "documented_by",
    "needs_clarification_between",
    "in_scope",
)

# -------------------------------------------------------------- record shape
QUESTION_FIELDS = {
    "question_id": str,
    "text": str,
    "scenario_id": (str, type(None)),
    "paraphrase_group_id": str,
    "session_id": (str, type(None)),
    "asked_at": (str, type(None)),
    "dataset_version": str,
    "corpus_version": str,
    "generation_method": str,
    "provenance": dict,
}
ANNOTATION_FIELDS = {
    "question_id": str,
    "intent_id": str,
    "secondary_intent_ids": list,
    "system_ids": list,
    "component_ids": list,
    "difficulty": str,
    "reasoning_type": str,
    "answerability": str,
    "required_evidence": list,
    "acceptable_evidence": list,
    "hard_negatives": list,
    "relevance": dict,
    "expected_structured_claims": list,
    "expected_response_behavior": str,
    "reference_answer": str,
    "annotation_status": str,
    "annotation_provenance": dict,
}
SPLIT_FIELDS = {
    "question_id": str,
    "leakage_group_id": str,
    "split": str,
    "benchmark_version": str,
}
# Keys that belong to the answer key and must never appear in a question record.
ANSWER_KEY_FIELDS = set(ANNOTATION_FIELDS) - {"question_id"}

QUESTION_ID = re.compile(r"^QC-\d{5}$")
SESSION_ID = re.compile(r"^SESS-\d{5}$")
PARAPHRASE_GROUP_ID = re.compile(r"^PG-[A-Z0-9-]+$")
LEAKAGE_GROUP_ID = re.compile(r"^LG-[A-Z0-9-]+$")


# ------------------------------------------------------------------ helpers
def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256(value: Any) -> str:
    text = value if isinstance(value, str) else canonical_json(value)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_text(text: str) -> str:
    """Case, punctuation and whitespace folded; used for duplicate checks."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def load_corpus(directory: Path = CORPUS_DIR) -> dict[str, Any]:
    """Every corpus file, parsed. Missing optional files load as empty."""
    review_log = directory / REVIEW_LOG_FILE
    return {
        "questions": read_jsonl(directory / QUESTIONS_FILE),
        "annotations": read_jsonl(directory / ANNOTATIONS_FILE),
        "splits": read_jsonl(directory / SPLITS_FILE),
        "taxonomy": json.loads((directory / TAXONOMY_FILE).read_text(encoding="utf-8")),
        "config": json.loads((directory / CONFIG_FILE).read_text(encoding="utf-8")),
        "manifest": json.loads((directory / MANIFEST_FILE).read_text(encoding="utf-8")),
        "review_log": read_jsonl(review_log) if review_log.exists() else [],
    }
