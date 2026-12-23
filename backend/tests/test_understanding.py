"""Mission 05A: entity resolution and the QuestionSpec (ADR 0008).

The questions here are written for these tests. They are not taken from the
question corpus, and the resolver has no list of corpus questions: each test
states the rule it checks.
"""

import pytest

from medgraph.understanding.knowledge import KnowledgeIndex, knowledge_index
from medgraph.understanding.resolve import resolve
from medgraph.understanding.spec import understand


@pytest.fixture(scope="module")
def index():
    return knowledge_index()


def refs(question, index):
    return [(r.kind, r.status, r.entity_id, r.candidates, r.method) for r in resolve(question, index).references]


# --- entity resolution ---------------------------------------------------------------


def test_exact_ids_resolve_in_any_case_and_keep_their_span(index):
    res = resolve("tell me about part-0012 and SYS-003", index)
    assert [(r.entity_id, r.method, r.status) for r in res.references[:2]] == [
        ("PART-0012", "exact_id", "resolved"), ("SYS-003", "exact_id", "resolved")]
    assert res.references[0].span == (14, 23)


def test_an_id_outside_the_dataset_is_kept_as_the_users_not_found_reference(index):
    [ref] = resolve("Where is SITE-042?", index).references
    assert (ref.status, ref.entity_id, ref.class_name) == ("not_found", "SITE-042", "HospitalSite")


def test_unknown_prefixes_are_not_entity_ids(index):
    assert resolve("Is ABC-1234 a part?", index).references == []


def test_full_model_name_model_code_and_device_type_resolve_to_the_one_system(index):
    assert refs("Infusion Pump Model IP-3 alarms", index)[0][:3] == ("system", "resolved", "SYS-004")
    assert refs("the IP-3 alarms", index)[0][:3] == ("system", "resolved", "SYS-004")
    assert refs("our infusion pump alarms", index)[0][:3] == ("system", "resolved", "SYS-004")
    assert refs("the MRI is down", index)[0][:3] == ("system", "resolved", "SYS-002")


def test_documented_synonym_resolves_and_is_labelled_as_a_synonym(index):
    [ref] = resolve("the MR scanner is down", index).references
    assert (ref.entity_id, ref.method) == ("SYS-002", "synonym")


def test_acronym_alias_needs_capitals(index):
    # "ct" inside a word, or written in lower case, is not the CT Scanner.
    assert all(r.entity_id != "SYS-001" for r in resolve("the act of strict checking", index).references)


def test_an_unknown_model_name_is_unresolved_never_the_nearest_system(index):
    for question in ("Where is CT Scanner Model CX-80?", "Is the Ventilator Model VT-9 installed?",
                     "Look up the CX-46"):
        res = resolve(question, index)
        unresolved = res.by_status("unresolved")
        assert unresolved, question
        assert not [r for r in res.references if r.kind == "system" and r.status == "resolved"], question


def test_site_first_word_resolves_when_capitalised(index):
    sites = [r for r in resolve("the analyzer at Larkmoor", index).references if r.kind == "site"]
    assert [(r.entity_id, r.method) for r in sites] == [("SITE-002", "site_word")]


def test_part_name_words_in_any_order_resolve_the_part(index):
    assert ("part", "resolved", "PART-0002", [], "part_name") in refs("the pump for tube cooling", index)


def test_a_shared_part_word_on_two_systems_is_ambiguous(index):
    [ref] = [r for r in resolve("the probe is faulty", index).references if r.kind == "part"]
    assert ref.status == "ambiguous" and set(ref.candidates) >= {"PART-0032", "PART-0044"}
    assert ref.note == "candidates on more than one system"


def test_a_named_system_narrows_part_candidates_to_that_system(index):
    [ref] = [r for r in resolve("the probe on the Lab Analyzer is faulty", index).references if r.kind == "part"]
    assert (ref.status, ref.entity_id) == ("resolved", "PART-0044")


def test_common_words_alone_never_pick_a_part(index):
    assert not [r for r in resolve("what is the main power input", index).references if r.kind == "part"]


def test_knowledge_index_is_rebuilt_for_another_dataset_identity(index):
    rows = {"PARTS": [{"part_id": "PART-0001", "name": "Widget", "criticality": "low",
                       "part_of_system_id": "SYS-001"}]}
    other = KnowledgeIndex.from_rows(rows, {"version": "fixture", "fingerprint": "f" * 64})
    assert other.labels == {"PART-0001": "Widget"} and other.fingerprint != index.fingerprint
    assert knowledge_index() is index  # the process index is unchanged and keyed by the verified identity


# --- QuestionSpec ------------------------------------------------------------------


@pytest.mark.parametrize("question, predicate, direction", [
    # Independently written pairs with opposite meanings.
    ("Which parts need PART-0001?", "med:dependsOn", "incoming"),
    ("What does PART-0001 need?", "med:dependsOn", "outgoing"),
    ("What does PART-0002 rely on?", "med:dependsOn", "outgoing"),
    ("Which parts rely on PART-0002?", "med:dependsOn", "incoming"),
    ("List the dependencies of PART-0006", "med:dependsOn", "outgoing"),
    ("List the dependents of PART-0006", "med:dependsOn", "incoming"),
    ("What does KA-025 supersede?", "med:supersedes", "outgoing"),
    ("What replaces KA-001?", "med:supersedes", "incoming"),
    ("What is PART-0030 part of?", "med:partOf", "outgoing"),
    ("What are the components of SYS-006?", "med:hasPart", "outgoing"),
    ("Which procedures apply to PART-0041?", "med:appliesTo", "incoming"),
    ("Who is WO-0007 assigned to?", "med:assignedTo", "outgoing"),
])
def test_relationship_and_direction_are_read_from_the_text(index, question, predicate, direction):
    spec = understand(question, index)
    assert (spec.requested.intent, spec.requested.predicate, spec.requested.direction) == (
        "relationship", predicate, direction)


def test_a_question_about_parts_that_depend_is_a_dependency_question_not_composition(index):
    spec = understand("What parts does SYS-002 depend on?", index)
    assert (spec.requested.predicate, spec.requested.direction) == ("med:dependsOn", "outgoing")


def test_count_classification_and_lookup_forms(index):
    assert understand("How many parts does SYS-008 have?", index).requested.intent == "count"
    spec = understand("Is SITE-003 an organization unit?", index)
    assert (spec.requested.intent, spec.requested.target_class) == ("classification", "OrganizationUnit")
    assert understand("Is FSE-002 a wizard?", index).requested.target_class is None
    assert understand("Describe PROC-004", index).requested.intent == "lookup"


def test_out_of_scope_terms_but_not_equipment_named_patient(index):
    assert understand("Can the patient take ibuprofen with this dose?", index).requested.intent == "out_of_scope"
    assert understand("Why does the Patient Monitor Model PM-8 display flicker?", index).requested.intent == "document"


def test_document_sections_follow_the_question_form(index):
    assert understand("Why does the ventilator oxygen cell drift?", index).requested.sections == ["Likely cause"]
    assert understand("How do I fix the reagent pump?", index).requested.sections == ["Resolution", "Checks"]
    assert understand("Is there a checklist for the photometer lamp?", index).requested.sections == ["Checks"]
    assert understand("Is the oxygen cell workaround still current?", index).requested.intent == "versions"


def test_spec_separates_requested_resolved_and_model_interpretation(index):
    spec = understand("What depends on PART-0003?", index)
    public = spec.public()
    assert public["requested"]["intent"] == "relationship"
    assert public["references"][0]["entity_id"] == "PART-0003"
    assert "model_interpretation" not in public  # nothing a model chose is part of this spec
    assert spec.mentioned_ids() == {"PART-0003"}


def test_several_parts_written_out_in_full_each_get_their_own_reference_and_span():
    k = knowledge_index()
    text = "Does the detector array rely on the collimator assembly?"
    parts = [r for r in resolve(text, k).references if r.kind == "part"]
    assert [(r.entity_id, r.status) for r in parts] == [("PART-0001", "resolved"), ("PART-0004", "resolved")]
    assert all(r.span is not None and text[r.span[0]:r.span[1]].casefold() == k.labels[r.entity_id].casefold()
               for r in parts)


def test_part_words_scattered_through_a_question_stay_one_best_reading():
    k = knowledge_index()
    parts = [r for r in resolve("The CX-64 gantry is grinding badly", k).references if r.kind == "part"]
    assert len(parts) == 1 and parts[0].entity_id == "PART-0005" and parts[0].span is None
