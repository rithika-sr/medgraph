"""Claim verifier tests on an isolated fixture world (never dataset v1).

The fixture world is small and written by hand here: three parts in a
dependency chain, one system, two articles, one procedure and one engineer.
Tool results are written in the shape the tools return, so the ledger is
exercised exactly as in a live request.
"""

import pytest

from medgraph.verification import verifier as verifier_module
from medgraph.verification.contracts import Claim
from medgraph.verification.ledger import EvidenceLedger, split_sections
from medgraph.verification.plan import parse_plan, to_claim
from medgraph.verification.trusted import TrustedView
from medgraph.verification.verifier import F15_NOTE, verify_claim

IDENTITY = {"id": "fixture-world", "version": "fixture", "fingerprint": "a" * 64}
OTHER = {"id": "fixture-world", "version": "other", "fingerprint": "b" * 64}
KA_BODY = ("Applies to: valve on Fixture Model FX-2. Symptom: Valve sticks.  Likely cause: Worn seal. "
           "Resolution: Replace the seal and run the leak test. "
           "Revision note: Revision 2 adds a pressure check before the seal is replaced.")
ENTITIES = {"PART-0101": "Part", "PART-0102": "Part", "PART-0103": "Part", "SYS-0101": "ProductSystem",
            "KA-101": "KnowledgeArticle", "KA-102": "KnowledgeArticle", "FSE-101": "FieldServiceEngineer",
            "PROC-101": "ServiceProcedure", "INC-0101": "Incident", "INC-0102": "Incident"}
FACTS = [("PART-0101", "med:dependsOn", "PART-0102"), ("PART-0102", "med:dependsOn", "PART-0103"),
         ("PART-0101", "med:partOf", "SYS-0101"), ("KA-102", "med:supersedes", "KA-101"),
         ("PROC-101", "med:appliesTo", "PART-0101")]
INFERRED = {
    ("PART-0101", "med:dependsOn", "PART-0103"): {
        "rule": "R1", "from": [FACTS[0], FACTS[1]], "axioms": [("med:dependsOn", "rdf:type", "owl:TransitiveProperty")]},
    ("SYS-0101", "med:hasPart", "PART-0101"): {
        "rule": "R2", "from": [FACTS[2]], "axioms": [("med:partOf", "owl:inverseOf", "med:hasPart")]},
    ("FSE-101", "rdf:type", "med:Person"): {
        "rule": "R3", "from": [("FSE-101", "rdf:type", "med:FieldServiceEngineer")],
        "axioms": [("med:FieldServiceEngineer", "rdfs:subClassOf", "med:Person")]},
}
RECORDS = {
    "PART-0101": {"id": "PART-0101", "class": "Part", "name": "Fixture valve", "criticality": "high"},
    "PART-0102": {"id": "PART-0102", "class": "Part", "name": "Fixture seal", "criticality": None},
    "PART-0103": {"id": "PART-0103", "class": "Part", "name": "Fixture spring", "criticality": "low"},
    "KA-101": {"id": "KA-101", "class": "KnowledgeArticle", "title": "Valve fix", "body_text": KA_BODY},
    "INC-0101": {"id": "INC-0101", "class": "Incident", "title": "Valve alarm"},
    "INC-0102": {"id": "INC-0102", "class": "Incident", "title": "Valve alarm"},
}


def view(**overrides):
    kw = dict(identity=IDENTITY, entities=ENTITIES, facts=FACTS, inferred=INFERRED, records=RECORDS)
    kw.update(overrides)
    return TrustedView.from_data(**kw)


def fact(s, p, o, source="asserted", **extra):
    out = {"fact": f"id:X/{s} {p} id:X/{o}" if not o.startswith("med:") else f"id:X/{s} {p} {o}", "source": source}
    out.update(extra)
    return out


REL_0101_OUT = ("get_relationship", {"found": True, "entity": "id:Part/PART-0101", "predicate": "med:dependsOn",
                                     "direction": "outgoing",
                                     "outgoing": [fact("PART-0101", "med:dependsOn", "PART-0102"),
                                                  fact("PART-0101", "med:dependsOn", "PART-0103", "inferred", rule="R1",
                                                       **{"from": ["id:X/PART-0101 med:dependsOn id:X/PART-0102",
                                                                   "id:X/PART-0102 med:dependsOn id:X/PART-0103"]})]})
REL_0101_IN_NONE = ("get_relationship", {"found": True, "entity": "id:Part/PART-0101", "predicate": "med:dependsOn",
                                         "direction": "incoming", "incoming_note": "none"})
ENTITY_0101 = ("get_entity", {"found": True, "entity": {"id": "PART-0101", "class": "Part", "part_id": "PART-0101",
                                                        "name": "Fixture valve", "criticality": "high",
                                                        "part_of_system_id": "SYS-0101"},
                              "relationships": ["outgoing med:partOf ProductSystem SYS-0101"]})
ENTITY_0102 = ("get_entity", {"found": True, "entity": {"id": "PART-0102", "class": "Part", "name": "Fixture seal",
                                                        "criticality": None}, "relationships": []})
KA_101 = ("get_entity", {"found": True, "entity": {"id": "KA-101", "class": "KnowledgeArticle", "title": "Valve fix",
                                                   "body_text": KA_BODY}, "relationships": []})
NOT_FOUND = ("get_entity", {"found": False, "class_name": "Part", "entity_id": "PART-0999"})
FSE_TYPES = ("reason_about", {"found": True, "entity": "id:FieldServiceEngineer/FSE-101", "no_facts_for": [],
                              "facts_by_predicate": {"rdf:type": {"outgoing": [
                                  fact("FSE-101", "rdf:type", "med:FieldServiceEngineer"),
                                  fact("FSE-101", "rdf:type", "med:Person", "inferred", rule="R3",
                                       **{"from": ["id:X/FSE-101 rdf:type med:FieldServiceEngineer"]})]}}})
SEARCH_ALARM = ("search_entities", {"matches": [{"id": "INC-0101", "class": "Incident", "label": "Valve alarm"},
                                                {"id": "INC-0102", "class": "Incident", "label": "Valve alarm"},
                                                {"id": "PART-0101", "class": "Part", "label": "Fixture valve"}]})


def ledger(*results, identity=IDENTITY):
    led = EvidenceLedger(identity)
    for i, (tool, result) in enumerate(results):
        led.register(f"call-{i + 1}", tool, {}, result)
    return led


def check(raw, *results, v=None, identity=None, led=None):
    v = v or view()
    claim = to_claim(raw, 1, identity if identity is not None else IDENTITY["fingerprint"])
    return verify_claim(claim, led or ledger(*results), v)


def rel(s, p, o, basis="any", **kw):
    return {"type": "relationship", "subject": s, "predicate": p, "object": o, "basis": basis, **kw}


# --- ledger ---------------------------------------------------------------------------


def test_ledger_assigns_sequential_ids_bound_to_the_dataset():
    led = ledger(REL_0101_OUT)
    ids = list(led.items)
    assert ids == ["E1", "E2", "E3"]
    assert {e.dataset_fingerprint for e in led.items.values()} == {IDENTITY["fingerprint"]}
    assert led.get("E1").evidence_type == "listing" and led.get("E1").content["complete"] is True
    assert led.get("E3").content["rule"] == "R1"
    again = ledger(REL_0101_OUT)
    assert [e.fingerprint for e in again.items.values()] == [e.fingerprint for e in led.items.values()]


def test_tool_errors_never_become_evidence():
    led = EvidenceLedger(IDENTITY)
    led.register_error("call-1", "get_entity", "Invalid arguments")
    assert len(led) == 0 and led.errors[0]["tool"] == "get_entity"


def test_not_found_becomes_absence_only():
    led = ledger(NOT_FOUND)
    assert [e.evidence_type for e in led.items.values()] == ["absence"]


def test_split_sections_reads_labelled_body():
    sections = dict(split_sections(KA_BODY))
    assert sections["Resolution"] == "Replace the seal and run the leak test."
    assert list(sections) == ["Applies to", "Symptom", "Likely cause", "Resolution", "Revision note"]


def test_record_fields_exclude_ids_and_body():
    led = ledger(KA_101)
    record = led.of_type("entity_record")[0]
    assert "body_text" not in record.content["fields"]
    assert len(led.of_type("document_section")) == 5


# --- relationships --------------------------------------------------------------------


def test_stated_relationship_supported_with_cited_evidence():
    r = check(rel("PART-0101", "med:dependsOn", "PART-0102", "stated", evidence=["E2"]), REL_0101_OUT)
    assert (r.status, r.evidence_provenance, r.world) == ("supported", "cited", "closed")


def test_verifier_resolves_uncited_evidence_and_says_so():
    r = check(rel("PART-0101", "dependsOn", "PART-0102"), REL_0101_OUT)
    assert r.status == "supported" and r.evidence_provenance == "resolved_by_verifier"


def test_reversed_direction_is_contradicted_by_complete_listing():
    r = check(rel("PART-0102", "med:dependsOn", "PART-0101"), REL_0101_OUT, REL_0101_IN_NONE)
    assert r.status == "contradicted" and r.world == "closed"


def test_reversed_direction_without_a_listing_is_only_insufficient():
    r = check(rel("PART-0103", "med:dependsOn", "PART-0101"), ENTITY_0102)
    assert r.status == "insufficient_evidence" and r.world == "open"


def test_wrong_predicate_violating_range_is_contradicted():
    r = check(rel("PART-0101", "med:partOf", "PART-0102"), REL_0101_OUT)
    assert r.status == "contradicted" and "ProductSystem" in r.reason


def test_unknown_predicate_is_unsupported_not_false():
    r = check(rel("PART-0102", "med:causes", "PART-0101"), REL_0101_OUT)
    assert r.status == "unsupported_claim_type"


@pytest.mark.parametrize("ctype", ["causal", "paraphrase", "recommendation", "temporal", "made_up_type"])
def test_unimplemented_claim_types_are_unsupported(ctype):
    r = check({"type": ctype, "subject": "PART-0101", "object": "x"}, REL_0101_OUT)
    assert r.status == "unsupported_claim_type"


def test_inferred_relationship_supported_with_rederived_proof():
    r = check(rel("PART-0101", "med:dependsOn", "PART-0103", "inferred"), REL_0101_OUT)
    assert r.status == "supported"
    assert r.proof["rule"] == "R1" and len(r.proof["premises"]) == 2


def test_inferred_fact_claimed_as_stated_is_contradicted():
    r = check(rel("PART-0101", "med:dependsOn", "PART-0103", "stated"), REL_0101_OUT)
    assert r.status == "contradicted" and "inferred" in r.reason


def test_stated_fact_claimed_as_inferred_is_contradicted():
    r = check(rel("PART-0101", "med:dependsOn", "PART-0102", "inferred"), REL_0101_OUT)
    assert r.status == "contradicted"


def test_proof_with_unasserted_premise_is_a_verification_error():
    bad = dict(INFERRED)
    bad[("PART-0101", "med:dependsOn", "PART-0103")] = {
        "rule": "R1", "from": [FACTS[0], ("PART-0102", "med:dependsOn", "PART-0199")], "axioms": []}
    r = check(rel("PART-0101", "med:dependsOn", "PART-0103"), REL_0101_OUT, v=view(inferred=bad))
    assert r.status == "verification_error" and "premise" in r.reason


def test_rule_outside_profile_is_a_verification_error():
    bad = dict(INFERRED)
    bad[("PART-0101", "med:dependsOn", "PART-0103")] = {"rule": "R9", "from": [FACTS[0], FACTS[1]], "axioms": []}
    r = check(rel("PART-0101", "med:dependsOn", "PART-0103"), REL_0101_OUT, v=view(inferred=bad))
    assert r.status == "verification_error"


def test_inverse_fact_supports_the_relationship_through_r2():
    r = check(rel("SYS-0101", "med:hasPart", "PART-0101", "inferred"), ENTITY_0101)
    assert r.status == "supported" and r.proof["rule"] == "R2"


def test_listing_that_disagrees_with_dataset_is_a_verification_error():
    tampered = ("get_relationship", {"found": True, "entity": "id:Part/PART-0101", "predicate": "med:dependsOn",
                                     "direction": "outgoing",
                                     "outgoing": [fact("PART-0101", "med:dependsOn", "PART-0102")]})
    r = check(rel("PART-0101", "med:dependsOn", "PART-0103"), tampered)
    assert r.status == "verification_error"


# --- references, evidence, staleness --------------------------------------------------


def test_fabricated_evidence_reference_is_invalid():
    r = check(rel("PART-0101", "med:dependsOn", "PART-0102", evidence=["E42"]), REL_0101_OUT)
    assert r.status == "invalid_reference" and "E42" in r.reason


def test_not_found_result_cited_for_a_positive_claim_is_invalid():
    r = check({"type": "existence", "subject": "PART-0999", "evidence": ["E1"]}, NOT_FOUND)
    assert r.status == "invalid_reference" and "not-found" in r.reason


def test_entity_outside_dataset_is_invalid_reference():
    r = check(rel("PART-0101", "med:dependsOn", "PART-0999"), REL_0101_OUT)
    assert r.status == "invalid_reference"


def test_evidence_from_another_dataset_is_stale():
    led = ledger(REL_0101_OUT, identity=OTHER)
    r = check(rel("PART-0101", "med:dependsOn", "PART-0102", evidence=["E2"]), led=led)
    assert r.status == "stale_evidence"


def test_claim_bound_to_another_dataset_is_stale():
    r = check(rel("PART-0101", "med:dependsOn", "PART-0102"), REL_0101_OUT, identity="b" * 64)
    assert r.status == "stale_evidence"


def test_shared_label_is_ambiguous_and_unique_label_resolves():
    assert check({"type": "existence", "subject": "Valve alarm"}, SEARCH_ALARM).status == "ambiguous"
    r = check({"type": "existence", "subject": "fixture  VALVE"}, SEARCH_ALARM)
    assert r.status == "supported" and r.evidence_provenance == "resolved_by_verifier"


def test_label_no_tool_returned_is_invalid_reference():
    assert check({"type": "existence", "subject": "Fixture spring"}, SEARCH_ALARM).status == "invalid_reference"


def test_malformed_claim_is_a_verification_error():
    r = check(rel("PART-0101", "med:dependsOn", "PART-0102", direction="sideways"), REL_0101_OUT)
    assert r.status == "verification_error"


def test_exception_inside_a_rule_is_reported_not_supported(monkeypatch):
    def boom(*args):
        raise RuntimeError("bug")

    monkeypatch.setitem(verifier_module.RULES, "relationship", boom)
    r = check(rel("PART-0101", "med:dependsOn", "PART-0102"), REL_0101_OUT)
    assert r.status == "verification_error"


# --- existence and classification -----------------------------------------------------


def test_nonexistence_needs_a_not_found_result():
    assert check({"type": "nonexistence", "subject": "PART-0999"}, NOT_FOUND).status == "supported"
    assert check({"type": "nonexistence", "subject": "PART-0999"}, REL_0101_OUT).status == "insufficient_evidence"


def test_nonexistence_of_an_existing_entity_is_contradicted():
    wrong_class = ("get_entity", {"found": False, "class_name": "ProductSystem", "entity_id": "PART-0101"})
    assert check({"type": "nonexistence", "subject": "PART-0101"}, wrong_class).status == "contradicted"


def test_classification_by_r3_and_contradiction_by_complete_type_listing():
    assert check({"type": "classification", "subject": "FSE-101", "object": "Person", "basis": "inferred"},
                 FSE_TYPES).status == "supported"
    assert check({"type": "classification", "subject": "FSE-101", "object": "med:Part"},
                 FSE_TYPES).status == "contradicted"


def test_classification_from_record_class():
    assert check({"type": "classification", "subject": "PART-0101", "object": "med:Part"},
                 ENTITY_0101).status == "supported"
    assert check({"type": "classification", "subject": "PART-0101", "object": "med:Person"},
                 ENTITY_0101).status == "contradicted"


# --- attributes -------------------------------------------------------------------------


def test_attribute_supported_after_normalisation_and_contradicted_on_mismatch():
    assert check({"type": "attribute", "subject": "PART-0101", "field": "criticality", "value": " HIGH "},
                 ENTITY_0101).status == "supported"
    r = check({"type": "attribute", "subject": "PART-0101", "field": "criticality", "value": "low"}, ENTITY_0101)
    assert r.status == "contradicted" and r.world == "closed"


def test_empty_attribute_and_unknown_attribute_are_open_world():
    assert check({"type": "attribute", "subject": "PART-0102", "field": "criticality", "value": "low"},
                 ENTITY_0102).status == "insufficient_evidence"
    r = check({"type": "attribute", "subject": "PART-0101", "field": "replaced_on", "value": "2025"}, ENTITY_0101)
    assert r.status == "insufficient_evidence" and r.world == "open"


def test_record_that_disagrees_with_dataset_is_a_verification_error():
    records = {**RECORDS, "PART-0101": {**RECORDS["PART-0101"], "criticality": "low"}}
    r = check({"type": "attribute", "subject": "PART-0101", "field": "criticality", "value": "high"},
              ENTITY_0101, v=view(records=records))
    assert r.status == "verification_error"


# --- collections, counts, closed-world negatives -----------------------------------------


def collection(items, scope, direction="outgoing"):
    return {"type": "collection", "subject": "PART-0101", "predicate": "med:dependsOn", "direction": direction,
            "items": items, "scope": scope}


def test_collection_complete_subset_and_wrong():
    assert check(collection(["PART-0102", "PART-0103"], "complete"), REL_0101_OUT).status == "supported"
    assert check(collection(["PART-0102"], "complete"), REL_0101_OUT).status == "contradicted"
    assert check(collection(["PART-0102"], "subset"), REL_0101_OUT).status == "supported"
    assert check(collection(["PART-0102", "SYS-0101"], "subset"), REL_0101_OUT).status == "contradicted"


TRUNCATED = ("get_relationship", {"found": True, "entity": "id:Part/PART-0101", "predicate": "med:dependsOn",
                                  "direction": "outgoing", "outgoing": [fact("PART-0101", "med:dependsOn", "PART-0102")],
                                  "outgoing_truncated": 1})


def test_truncated_listing_never_confirms_completeness():
    assert check(collection(["PART-0102"], "complete"), TRUNCATED).status == "insufficient_evidence"
    assert check(collection(["PART-0103"], "subset"), TRUNCATED).status == "insufficient_evidence"
    assert check(rel("PART-0101", "med:dependsOn", "PART-0102"), TRUNCATED).status == "supported"


def test_count_uses_the_reported_total_even_when_truncated():
    count = {"type": "count", "subject": "PART-0101", "predicate": "med:dependsOn", "direction": "outgoing"}
    assert check({**count, "value": 2, "scope": "exact"}, TRUNCATED).status == "supported"
    assert check({**count, "value": 3, "scope": "exact"}, REL_0101_OUT).status == "contradicted"
    assert check({**count, "value": 1, "scope": "at_least"}, REL_0101_OUT).status == "supported"
    assert check({**count, "value": "many"}, REL_0101_OUT).status == "invalid_reference"
    assert check({**count, "value": True}, REL_0101_OUT).status == "invalid_reference"


def test_no_relationship_supported_contradicted_or_open():
    none_in = {"type": "no_relationship", "subject": "PART-0101", "predicate": "med:dependsOn", "direction": "incoming"}
    assert check(none_in, REL_0101_IN_NONE).status == "supported"
    assert check({**none_in, "direction": "outgoing"}, REL_0101_OUT).status == "contradicted"
    assert check(none_in, ENTITY_0101).status == "insufficient_evidence"


# --- documents and F-15 ------------------------------------------------------------------


def quote(text, section="Resolution", subject="KA-101"):
    return {"type": "quotation", "subject": subject, "section": section, "text": text}


def test_exact_quotation_supported_with_whitespace_tolerance_only():
    assert check(quote("Replace  the seal and run the leak test"), KA_101).status == "supported"
    assert check(quote("replace the seal and run the leak test"), KA_101).status == "insufficient_evidence"
    assert check(quote("Swap the seal, then test for leaks"), KA_101).status == "insufficient_evidence"
    assert check(quote("Replace the seal", section=None), KA_101).status == "supported"


def test_quotation_section_and_subject_are_checked():
    assert check(quote("Replace the seal", section="Symptom"), KA_101).status == "insufficient_evidence"
    assert check(quote("Replace the seal", section="Summary"), KA_101).status == "invalid_reference"
    assert check(quote("Fixture valve", subject="PART-0101"), ENTITY_0101).status == "invalid_reference"
    assert check(quote("Replace the seal"), REL_0101_OUT).status == "insufficient_evidence"


def test_revision_note_quotation_carries_the_f15_caveat():
    r = check(quote("Revision 2 adds a pressure check before the seal is replaced.", section="Revision note"), KA_101)
    assert r.status == "supported" and F15_NOTE in r.reason


def test_revision_note_is_not_proof_of_the_change():
    r = check({"type": "document_change", "subject": "KA-101", "object": "adds a pressure check"}, KA_101)
    assert r.status == "unsupported_claim_type" and "F-15" in r.reason


def test_document_text_that_disagrees_with_dataset_is_a_verification_error():
    records = {**RECORDS, "KA-101": {**RECORDS["KA-101"], "body_text": "Resolution: Something else."}}
    r = check(quote("Replace the seal"), KA_101, v=view(records=records))
    assert r.status == "verification_error"


# --- plan parsing ------------------------------------------------------------------------


def test_plan_parses_fenced_json_and_aliases():
    plan = parse_plan('```json\n{"status": "answered", "claims": [{"type": "fact", "subject": "PART-0101", '
                      '"predicate": "med:dependsOn", "object": "PART-0102", "evidence": "E1"}]}\n```', "a" * 64)
    assert plan.kind == "answer"
    claim = plan.claims[0]
    assert (claim.claim_type, claim.evidence_refs, claim.dataset_identity) == ("relationship", ["E1"], "a" * 64)


def test_plan_without_json_is_none_and_odd_items_become_malformed():
    assert parse_plan("PART-0101 depends on PART-0102.", None) is None
    plan = parse_plan('{"status": "weird", "claims": ["text", {"type": "count", "scope": "lots"}]}', None)
    assert plan.kind == "answer"
    assert [c.claim_type for c in plan.claims] == ["malformed", "malformed"]


def test_claim_contract_rejects_unknown_fields():
    with pytest.raises(Exception):
        Claim(claim_id="C1", claim_type="existence", subject="PART-0101", sql="SELECT 1")


def test_r1_proof_over_a_longer_chain_is_rederived():
    chain = [("PART-0101", "med:dependsOn", "PART-0102"), ("PART-0102", "med:dependsOn", "PART-0103"),
             ("PART-0103", "med:dependsOn", "PART-0104")]
    entities = {**ENTITIES, "PART-0104": "Part"}
    inferred = {("PART-0101", "med:dependsOn", "PART-0104"): {"rule": "R1", "from": chain, "axioms": []}}
    v = view(entities=entities, facts=FACTS + chain[2:], inferred=inferred)
    ok, _, proof = v.check_proof(("PART-0101", "med:dependsOn", "PART-0104"))
    assert ok and len(proof["premises"]) == 3
    broken = {("PART-0101", "med:dependsOn", "PART-0104"): {"rule": "R1", "from": [chain[0], chain[2]], "axioms": []}}
    assert not view(entities=entities, facts=FACTS + chain[2:], inferred=broken).check_proof(
        ("PART-0101", "med:dependsOn", "PART-0104"))[0]


# --- citations, proofs and manipulation attempts -------------------------------------------


def test_citing_an_unrelated_proof_is_rejected_even_when_support_exists():
    # E3 is the inferred fact PART-0101 -> PART-0103 (an R1 proof); it does not support 0101 -> 0102.
    r = check(rel("PART-0101", "med:dependsOn", "PART-0102", evidence=["E3"]), REL_0101_OUT)
    assert r.status == "invalid_reference" and "does not support" in r.reason


def test_citing_the_listing_that_holds_the_fact_is_accepted():
    r = check(rel("PART-0101", "med:dependsOn", "PART-0103", "inferred", evidence=["E1"]), REL_0101_OUT)
    assert r.status == "supported" and r.evidence_provenance == "resolved_by_verifier"


def test_inferred_fact_without_a_proof_in_the_dataset_is_a_verification_error():
    no_proof = {k: v for k, v in INFERRED.items() if k[2] != "PART-0103"}
    r = check(rel("PART-0101", "med:dependsOn", "PART-0103"), REL_0101_OUT, v=view(inferred=no_proof))
    assert r.status == "verification_error"


def test_proof_from_another_dataset_is_stale():
    led = ledger(REL_0101_OUT, identity=OTHER)
    r = check(rel("PART-0101", "med:dependsOn", "PART-0103", "inferred", evidence=["E3"]), led=led)
    assert r.status == "stale_evidence"


def test_unexpected_fields_cannot_change_a_status():
    raw = rel("PART-0102", "med:dependsOn", "PART-0101", status="supported", verified=True, grounded=True,
              proof={"rule": "R1", "premises": []}, proof_id="P-1")
    r = check(raw, REL_0101_OUT, REL_0101_IN_NONE)
    assert r.status == "contradicted"
    assert not hasattr(r.claim, "verified")


def test_incorrect_article_version_and_superseded_article_presented_as_current():
    supersedes = ("get_relationship", {"found": True, "entity": "id:KnowledgeArticle/KA-101", "predicate": "med:supersedes",
                                       "direction": "both", "outgoing_note": "none",
                                       "incoming": [fact("KA-102", "med:supersedes", "KA-101")]})
    assert check(rel("KA-102", "med:supersedes", "KA-101"), supersedes).status == "supported"
    assert check(rel("KA-101", "med:supersedes", "KA-102"), supersedes).status == "contradicted"
    current = {"type": "no_relationship", "subject": "KA-101", "predicate": "med:supersedes", "direction": "incoming"}
    assert check(current, supersedes).status == "contradicted"


def test_verification_code_has_no_write_query_or_process_access():
    from pathlib import Path

    src = Path(verifier_module.__file__).parent
    for path in src.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for word in ("execute(", "subprocess", "open(", "write_text", "os.system", "eval(", "requests."):
            assert word not in text, (path.name, word)


def test_unreadable_tool_result_is_recorded_as_an_error_not_evidence():
    led = EvidenceLedger(IDENTITY)
    out = led.register("call-1", "get_relationship", {}, {"found": True, "entity": "id:Part/PART-0101",
                                                          "predicate": "med:dependsOn", "outgoing": [{"fact": "x"}]})
    assert out == [] and len(led) == 0 and "unreadable" in led.errors[0]["error"]


def test_literal_attributes_in_reasoning_results_are_not_listings():
    result = {"found": True, "entity": "id:Part/PART-0101", "no_facts_for": [], "facts_by_predicate": {
        "med:title": {"outgoing": [{"fact": 'id:Part/PART-0101 med:title Fixture valve with spaces', "source": "asserted"}]},
        "med:dependsOn": {"outgoing": [fact("PART-0101", "med:dependsOn", "PART-0102")]}}}
    led = ledger(("reason_about", result))
    assert {e.content["predicate"] for e in led.of_type("listing")} == {"med:dependsOn"}


def test_untyped_claims_in_a_not_found_plan_are_nonexistence_claims():
    plan = parse_plan('{"status": "not_found", "claims": [{"subject": "PART-0999", "evidence": ["E1"]}]}', None)
    assert plan.claims[0].claim_type == "nonexistence"
    other = parse_plan('{"status": "answer", "claims": [{"subject": "PART-0999"}]}', None)
    assert other.claims[0].claim_type == "malformed"


REASON_0101 = ("reason_about", {"found": True, "entity": "id:Part/PART-0101", "no_facts_for": [], "facts_by_predicate": {
    "med:dependsOn": {"outgoing": [fact("PART-0101", "med:dependsOn", "PART-0102")]},
    "med:partOf": {"outgoing": [fact("PART-0101", "med:partOf", "SYS-0101")]},
}})


def test_citing_another_listing_from_the_same_call_is_rejected():
    led = ledger(REASON_0101)
    listings = {(e.content["predicate"], e.content["direction"]): e.evidence_id for e in led.of_type("listing")}
    part_of, depends_on = listings[("med:partOf", "outgoing")], listings[("med:dependsOn", "outgoing")]
    wrong = check(rel("PART-0101", "med:dependsOn", "PART-0102", evidence=[part_of]), led=led)
    assert wrong.status == "invalid_reference"
    right = check(rel("PART-0101", "med:dependsOn", "PART-0102", evidence=[depends_on]), led=led)
    assert right.status == "supported"


# --- Mission 05A: the opt-in citation repair policy (ADR 0008) -------------------------


def repair(raw, led):
    return verify_claim(to_claim(raw, 1, IDENTITY["fingerprint"]), led, view(), citation_policy="repair")


def test_repair_replaces_a_wrong_citation_from_this_request_and_keeps_the_original():
    led = ledger(REASON_0101)
    listings = {(e.content["predicate"], e.content["direction"]): e.evidence_id for e in led.of_type("listing")}
    part_of = listings[("med:partOf", "outgoing")]
    raw = rel("PART-0101", "med:dependsOn", "PART-0102", evidence=[part_of])
    assert check(raw, led=led).status == "invalid_reference"  # strict, the default, is unchanged
    fixed = repair(raw, led)
    assert fixed.status == "supported" and fixed.evidence_provenance == "resolved_by_verifier"
    assert fixed.citation_repair["original"] == [part_of]
    assert fixed.citation_repair["resolved"] == fixed.evidence_used and part_of not in fixed.evidence_used
    assert fixed.claim.evidence_refs == [part_of]  # the claim itself is not rewritten


def test_repair_never_accepts_an_invented_evidence_id():
    led = ledger(REASON_0101)
    assert repair(rel("PART-0101", "med:dependsOn", "PART-0102", evidence=["E99"]), led).status == "invalid_reference"


def test_repair_never_uses_a_not_found_item_as_a_citation():
    led = ledger(REASON_0101, NOT_FOUND)
    absence = led.of_type("absence")[0].evidence_id
    out = repair(rel("PART-0101", "med:dependsOn", "PART-0102", evidence=[absence]), led)
    assert out.status == "invalid_reference" and out.citation_repair is None


def test_repair_does_not_rescue_a_false_or_unsupported_claim():
    led = ledger(REASON_0101)
    assert repair(rel("PART-0102", "med:dependsOn", "PART-0101", evidence=["E1"]), led).status != "supported"
    assert repair(rel("PART-0103", "med:dependsOn", "PART-0101"), ledger()).status == "insufficient_evidence"


def test_repair_does_not_cross_datasets():
    led = ledger(REASON_0101, identity=OTHER)
    out = repair(rel("PART-0101", "med:dependsOn", "PART-0102", evidence=["E1"]), led)
    assert out.status == "stale_evidence"
