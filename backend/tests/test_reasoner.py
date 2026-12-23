"""Tests for the RDF graph builder and the bounded R1/R2/R3 reasoner (no Snowflake)."""

from collections import Counter
from pathlib import Path

import pytest
from pyshacl import validate
from rdflib import Graph, Literal
from rdflib.namespace import OWL, RDF, RDFS, XSD

from medgraph.graph.build_graph import MED, build_asserted_graph, instance_iri
from medgraph.graph.reasoner import load_ontology, reason
from medgraph.synthetic_data import generate_dataset

SHAPES_FILE = Path(__file__).resolve().parents[2] / "ontology" / "shapes.ttl"


def part(pid):
    return instance_iri("Part", pid)


def article(aid):
    return instance_iri("KnowledgeArticle", aid)


@pytest.fixture(scope="module")
def ontology():
    return load_ontology()


@pytest.fixture(scope="module")
def asserted():
    return build_asserted_graph(generate_dataset(seed=42))


@pytest.fixture(scope="module")
def result(asserted, ontology):
    return reason(asserted, ontology)


@pytest.fixture(scope="module")
def proofs_by_triple(result):
    return {p["inferred"]: p for p in result[1]}


# --- Graph builder ------------------------------------------------------------


def test_asserted_graph_triple_count(asserted):
    # 254 type + 245 datatype + 231 FK + 50 affects + 74 edge-table triples
    # (30 dependsOn + 7 supersedes + 25 documents + 12 appliesTo; Mission 01)
    assert len(asserted) == 854


def test_asserted_graph_has_typed_literals(asserted):
    ka = article("KA-001")
    assert (ka, MED.publishedOn, None) in asserted
    (published,) = asserted.objects(ka, MED.publishedOn)
    assert published.datatype == XSD.date
    # Strings are plain literals (RDF 1.1 xsd:string), matching shapes.ttl sh:in values.
    (serial,) = asserted.objects(instance_iri("ProductSystem", "SYS-001"), MED.serialNumber)
    assert serial == Literal("SN-263032") and serial.datatype is None
    (status,) = asserted.objects(instance_iri("WorkOrder", "WO-0001"), MED.status)
    assert status == Literal("closed")


def test_asserted_graph_has_no_inferred_facts(asserted):
    assert not list(asserted.triples((None, MED.hasPart, None)))
    assert not list(asserted.triples((None, MED.employs, None)))
    assert not list(asserted.triples((None, RDF.type, MED.Person)))
    assert not list(asserted.triples((None, RDF.type, MED.BusinessEntity)))


def test_asserted_graph_conforms_to_shapes(asserted):
    shapes = Graph().parse(SHAPES_FILE, format="turtle")
    conforms, _, report = validate(asserted, shacl_graph=shapes)
    assert conforms, report


# --- R1: transitivity -----------------------------------------------------------


def test_r1_depends_on_chain_closure(asserted, proofs_by_triple):
    # Asserted chain (seed 42): PART-0002 -> PART-0004 -> PART-0005 -> PART-0001
    e1 = (part("PART-0002"), MED.dependsOn, part("PART-0004"))
    e2 = (part("PART-0004"), MED.dependsOn, part("PART-0005"))
    e3 = (part("PART-0005"), MED.dependsOn, part("PART-0001"))
    for edge in (e1, e2, e3):
        assert edge in asserted

    expected = {
        (part("PART-0002"), MED.dependsOn, part("PART-0005")): [e1, e2],
        (part("PART-0004"), MED.dependsOn, part("PART-0001")): [e2, e3],
        (part("PART-0002"), MED.dependsOn, part("PART-0001")): [e1, e2, e3],
    }
    for triple, chain in expected.items():
        proof = proofs_by_triple[triple]
        assert proof["rule"] == "R1"
        assert proof["from"] == chain
        assert proof["axioms"] == [(MED.dependsOn, RDF.type, OWL.TransitiveProperty)]


def test_r1_supersedes_lineage_chain(proofs_by_triple):
    # Four revisions of one article series (seed 42, scenario SC-01).
    triple = (article("KA-025"), MED.supersedes, article("KA-001"))
    proof = proofs_by_triple[triple]
    assert proof["rule"] == "R1"
    assert [(s, o) for s, _, o in proof["from"]] == [
        (article("KA-025"), article("KA-014")),
        (article("KA-014"), article("KA-008")),
        (article("KA-008"), article("KA-001")),
    ]


def test_r1_supersedes_stays_within_one_documented_part(asserted, result):
    inferred, _ = result
    for s, _, o in inferred.triples((None, MED.supersedes, None)):
        assert set(asserted.objects(s, MED.documents)) == set(asserted.objects(o, MED.documents))


def test_r1_never_infers_self_loops(result):
    inferred, _ = result
    for prop in (MED.dependsOn, MED.supersedes):
        assert all(s != o for s, _, o in inferred.triples((None, prop, None)))


# --- R2: inverses ---------------------------------------------------------------


def test_r2_part_of_infers_has_part(asserted, proofs_by_triple):
    source = (part("PART-0001"), MED.partOf, instance_iri("ProductSystem", "SYS-001"))
    assert source in asserted
    triple = (instance_iri("ProductSystem", "SYS-001"), MED.hasPart, part("PART-0001"))
    proof = proofs_by_triple[triple]
    assert proof["rule"] == "R2"
    assert proof["from"] == [source]
    assert proof["axioms"] == [(MED.hasPart, OWL.inverseOf, MED.partOf)] or proof["axioms"] == [
        (MED.partOf, OWL.inverseOf, MED.hasPart)
    ]


# --- R3: subclass types -------------------------------------------------------------


def test_r3_engineer_is_person_and_business_entity(proofs_by_triple):
    fse = instance_iri("FieldServiceEngineer", "FSE-001")
    asserted_type = (fse, RDF.type, MED.FieldServiceEngineer)

    person = proofs_by_triple[(fse, RDF.type, MED.Person)]
    assert person["rule"] == "R3"
    assert person["from"] == [asserted_type]
    assert person["axioms"] == [(MED.FieldServiceEngineer, RDFS.subClassOf, MED.Person)]

    entity = proofs_by_triple[(fse, RDF.type, MED.BusinessEntity)]
    assert entity["rule"] == "R3"
    assert entity["from"] == [asserted_type]
    assert entity["axioms"] == [
        (MED.FieldServiceEngineer, RDFS.subClassOf, MED.Person),
        (MED.Person, RDFS.subClassOf, MED.BusinessEntity),
    ]


# --- Separation, proofs, determinism ---------------------------------------------


def test_reasoning_does_not_mutate_asserted_graph(ontology):
    asserted = build_asserted_graph(generate_dataset(seed=42))
    snapshot = set(asserted)
    inferred, _ = reason(asserted, ontology)
    assert set(asserted) == snapshot
    assert not (set(inferred) & snapshot)


def test_every_inferred_triple_has_exactly_one_valid_proof(asserted, ontology, result):
    inferred, proofs = result
    assert len(proofs) == len(inferred)
    assert {p["inferred"] for p in proofs} == set(inferred)
    for p in proofs:
        assert p["rule"] in {"R1", "R2", "R3"}
        assert p["from"] and all(t in asserted for t in p["from"]), p
        assert p["axioms"] and all(t in ontology for t in p["axioms"]), p


def test_rule_counts(result):
    counts = Counter(p["rule"] for p in result[1])
    assert counts == {"R1": 11, "R2": 281, "R3": 508}


def test_reasoning_is_deterministic(ontology):
    a1 = build_asserted_graph(generate_dataset(seed=42))
    a2 = build_asserted_graph(generate_dataset(seed=42))
    inferred1, proofs1 = reason(a1, ontology)
    inferred2, proofs2 = reason(a2, ontology)
    assert set(inferred1) == set(inferred2)
    assert proofs1 == proofs2


def test_asserted_vs_inferred_summary(asserted, result):
    inferred, _ = result
    print(f"\nasserted triples: {len(asserted)}  inferred triples: {len(inferred)}")
    assert (len(asserted), len(inferred)) == (854, 800)
