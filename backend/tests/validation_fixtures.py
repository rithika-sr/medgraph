"""Invalid-dataset fixtures for medgraph.validation.

Each fixture copies the valid seed-42 dataset (or answer key) and breaks one
thing. ``primary`` is the rule written to catch it; ``fires`` is the full set
of rules that report it. A single defect often breaks several invariants at
once (a misdirected article also breaks its lineage and the answer key); the
overlap is recorded here instead of weakening any rule.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Callable


def _edge(data, code, src):
    return next(r for r in data["ENTITY_RELATIONSHIPS"]
                if r["relationship_code"] == code and r["source_id"] == src)


def _add(data, code, src, src_cls, tgt, tgt_cls):
    data["ENTITY_RELATIONSHIPS"].append({"source_id": src, "source_class": src_cls,
                                         "relationship_code": code, "target_id": tgt,
                                         "target_class": tgt_cls})


def _row(data, table, col, value):
    return next(r for r in data[table] if r[col] == value)


def cross_subject_article(d, key, q):
    _edge(d, "DOCUMENTS", "KA-006")["target_id"] = "PART-0004"  # the v0 defect


def cross_series_supersedes(d, key, q):
    _add(d, "SUPERSEDES", "KA-019", "KnowledgeArticle", "KA-016", "KnowledgeArticle")


def reversed_supersedes(d, key, q):
    e = _edge(d, "SUPERSEDES", "KA-016")
    e["source_id"], e["target_id"] = e["target_id"], e["source_id"]


def supersedes_cycle(d, key, q):
    _add(d, "SUPERSEDES", "KA-001", "KnowledgeArticle", "KA-025", "KnowledgeArticle")


def stated_inferred_supersedes(d, key, q):
    _add(d, "SUPERSEDES", "KA-025", "KnowledgeArticle", "KA-001", "KnowledgeArticle")


def misapplied_procedure(d, key, q):
    _edge(d, "APPLIES_TO", "PROC-004")["target_id"] = "PART-0005"


def procedure_without_applicability(d, key, q):
    d["ENTITY_RELATIONSHIPS"].remove(_edge(d, "APPLIES_TO", "PROC-001"))


def incident_symptom_mismatch(d, key, q):
    _row(d, "INCIDENTS", "incident_id", "INC-0005")["title"] = "Gantry rotation noise: Display panel"


def dangling_dependency(d, key, q):
    _edge(d, "DEPENDS_ON", "PART-0004")["target_id"] = "PART-9999"


def duplicate_document_edge(d, key, q):
    e = _edge(d, "DOCUMENTS", "KA-010")
    d["ENTITY_RELATIONSHIPS"].append(dict(e))


def wrong_department_assignment(d, key, q):
    wo = _row(d, "WORK_ORDERS", "work_order_id", "WO-0001")  # an MR-15 incident (DEPT-001)
    wo["assigned_to_engineer_id"] = next(
        e["engineer_id"] for e in d["FIELD_SERVICE_ENGINEERS"]
        if e["employed_by_department_id"] == "DEPT-005")


def gap_system_documented(d, key, q):
    _edge(d, "DOCUMENTS", "KA-022")["target_id"] = "PART-0022"  # IP-3 occlusion sensor


def work_order_before_incident(d, key, q):
    wo = _row(d, "WORK_ORDERS", "work_order_id", "WO-0002")
    inc = _row(d, "INCIDENTS", "incident_id", wo["addresses_incident_id"])
    wo["created_at"] = inc["created_at"] - timedelta(hours=1)


def template_text_in_body(d, key, q):
    _row(d, "KNOWLEDGE_ARTICLES", "article_id", "KA-002")["body_text"] += (
        " Replace the part if measured values fall outside the published tolerance.")


def answer_key_contradicts_catalog(d, key, q):
    key["system_symptom_components"]["CT Scanner Model CX-64"]["Gantry rotation noise"] = "Slip ring"


def question_cites_missing_entity(d, key, q):
    q["questions"][0]["expected_evidence"]["exact"].append("KA-099")


def fake_gap_question(d, key, q):
    # Claims the documented detector array has no document.
    q["questions"].append({**q["questions"][12], "id": "Q-900",
                           "expected_evidence": {"exact": [], "acceptable": ["PART-0001"], "distractors": []}})


def duplicate_primary_key(d, key, q):
    _row(d, "PARTS", "part_id", "PART-0045")["part_id"] = "PART-0044"


def dependency_crosses_systems(d, key, q):
    _edge(d, "DEPENDS_ON", "PART-0002")["target_id"] = "PART-0045"  # CT part -> LA-9 part


def incident_names_other_equipment(d, key, q):
    _row(d, "INCIDENTS", "incident_id", "INC-0005")["affects_equipment_id"] = "PART-0017"


@dataclass(frozen=True)
class Fixture:
    name: str
    mutate: Callable
    primary: str
    fires: frozenset[str]


def F(name, mutate, primary, *fires):
    return Fixture(name, mutate, primary, frozenset((primary, *fires)))


FIXTURES = (
    F("cross_subject_article", cross_subject_article, "C-01", "C-03", "C-14", "G-01", "G-02"),
    F("cross_series_supersedes", cross_series_supersedes, "C-03", "C-04", "G-01", "G-02", "I-01"),
    F("reversed_supersedes", reversed_supersedes, "C-04", "C-03", "G-01", "G-02"),
    F("supersedes_cycle", supersedes_cycle, "C-05", "C-03", "C-04", "G-01"),
    F("stated_inferred_supersedes", stated_inferred_supersedes, "C-04", "C-03", "G-01", "G-02"),
    F("misapplied_procedure", misapplied_procedure, "C-06", "G-01", "G-02"),
    F("procedure_without_applicability", procedure_without_applicability, "C-10", "S-01", "G-01"),
    F("incident_symptom_mismatch", incident_symptom_mismatch, "C-07"),
    F("dangling_dependency", dangling_dependency, "C-08", "G-02"),
    F("duplicate_document_edge", duplicate_document_edge, "C-09", "C-10"),
    F("wrong_department_assignment", wrong_department_assignment, "C-11"),
    F("gap_system_documented", gap_system_documented, "C-12", "C-01", "C-14", "G-01", "G-02", "G-04"),
    F("work_order_before_incident", work_order_before_incident, "C-13"),
    F("template_text_in_body", template_text_in_body, "C-14"),
    F("answer_key_contradicts_catalog", answer_key_contradicts_catalog, "G-03"),
    F("question_cites_missing_entity", question_cites_missing_entity, "G-04"),
    F("fake_gap_question", fake_gap_question, "G-04"),
    F("dependency_crosses_systems", dependency_crosses_systems, "C-02"),
    F("incident_names_other_equipment", incident_names_other_equipment, "C-02", "C-07"),
    F("duplicate_primary_key", duplicate_primary_key, "S-02", "S-01", "C-01", "C-08", "C-14", "G-01"),
)
