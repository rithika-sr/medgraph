"""Structural and SHACL validation tests for the MedGraph ontology.

All instance data in this module is synthetic.
"""

from pathlib import Path

import pytest
from pyshacl import validate
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SH, XSD

ONTOLOGY_DIR = Path(__file__).resolve().parents[2] / "ontology"
ONTOLOGY_FILE = ONTOLOGY_DIR / "medgraph.ttl"
SHAPES_FILE = ONTOLOGY_DIR / "shapes.ttl"

MED = Namespace("https://medgraph.dev/ontology#")
EX = Namespace("https://medgraph.dev/data/test#")

# class -> expected rdfs:subClassOf parent (None for the root)
EXPECTED_PARENTS = {
    MED.BusinessEntity: None,
    MED.OrganizationUnit: MED.BusinessEntity,
    MED.Person: MED.BusinessEntity,
    MED.Equipment: MED.BusinessEntity,
    MED.KnowledgeResource: MED.BusinessEntity,
    MED.Event: MED.BusinessEntity,
    MED.Department: MED.OrganizationUnit,
    MED.HospitalSite: MED.OrganizationUnit,
    MED.FieldServiceEngineer: MED.Person,
    MED.ProductSystem: MED.Equipment,
    MED.Part: MED.Equipment,
    MED.ServiceProcedure: MED.KnowledgeResource,
    MED.KnowledgeArticle: MED.KnowledgeResource,
    MED.WorkOrder: MED.Event,
    MED.Incident: MED.Event,
}

EXPECTED_SOURCE_TABLES = {
    MED.Department: "MEDGRAPH_DB.CORE.DEPARTMENTS",
    MED.HospitalSite: "MEDGRAPH_DB.CORE.HOSPITAL_SITES",
    MED.FieldServiceEngineer: "MEDGRAPH_DB.CORE.FIELD_SERVICE_ENGINEERS",
    MED.ProductSystem: "MEDGRAPH_DB.CORE.PRODUCT_SYSTEMS",
    MED.Part: "MEDGRAPH_DB.CORE.PARTS",
    MED.ServiceProcedure: "MEDGRAPH_DB.CORE.SERVICE_PROCEDURES",
    MED.KnowledgeArticle: "MEDGRAPH_DB.CORE.KNOWLEDGE_ARTICLES",
    MED.WorkOrder: "MEDGRAPH_DB.CORE.WORK_ORDERS",
    MED.Incident: "MEDGRAPH_DB.CORE.INCIDENTS",
}

EXPECTED_INVERSES = {
    MED.partOf: MED.hasPart,
    MED.employs: MED.employedBy,
    MED.assignedTo: MED.hasAssignee,
    MED.installedAt: MED.hostsSystem,
    MED.addresses: MED.addressedBy,
    MED.affects: MED.affectedBy,
}


@pytest.fixture(scope="module")
def ontology() -> Graph:
    g = Graph()
    g.parse(ONTOLOGY_FILE, format="turtle")
    return g


@pytest.fixture(scope="module")
def shapes() -> Graph:
    g = Graph()
    g.parse(SHAPES_FILE, format="turtle")
    return g


# ---------------------------------------------------------------------------
# Ontology structure
# ---------------------------------------------------------------------------


def test_ontology_parses(ontology: Graph) -> None:
    assert len(ontology) > 0
    header = URIRef("https://medgraph.dev/ontology")
    assert (header, RDF.type, OWL.Ontology) in ontology
    assert ontology.value(header, OWL.versionInfo) == Literal("0.1.0")


@pytest.mark.parametrize("cls,parent", EXPECTED_PARENTS.items())
def test_class_exists_with_correct_parent(ontology: Graph, cls, parent) -> None:
    assert (cls, RDF.type, OWL.Class) in ontology, f"{cls} not declared"
    parents = set(ontology.objects(cls, RDFS.subClassOf))
    if parent is None:
        assert parents == set(), f"{cls} should be a root class"
    else:
        assert parents == {parent}, f"{cls} parents {parents}, expected {parent}"


def test_source_table_only_on_concrete_classes(ontology: Graph) -> None:
    for cls in EXPECTED_PARENTS:
        actual = ontology.value(cls, MED.sourceTable)
        expected = EXPECTED_SOURCE_TABLES.get(cls)
        if expected is None:
            assert actual is None, f"abstract {cls} must not have sourceTable"
        else:
            assert actual == Literal(expected), f"{cls} sourceTable {actual}"


def test_object_properties_have_resolvable_domain_and_range(ontology: Graph) -> None:
    props = set(ontology.subjects(RDF.type, OWL.ObjectProperty))
    assert props, "no object properties declared"
    for prop in props:
        for axis in (RDFS.domain, RDFS.range):
            targets = list(ontology.objects(prop, axis))
            assert len(targets) == 1, f"{prop} needs exactly one {axis}"
            assert (targets[0], RDF.type, OWL.Class) in ontology, (
                f"{prop} {axis} {targets[0]} is not a defined class"
            )


@pytest.mark.parametrize("prop", [MED.dependsOn, MED.supersedes])
def test_transitive_properties(ontology: Graph, prop) -> None:
    assert (prop, RDF.type, OWL.TransitiveProperty) in ontology


@pytest.mark.parametrize("prop,inverse", EXPECTED_INVERSES.items())
def test_inverse_pairs(ontology: Graph, prop, inverse) -> None:
    assert (prop, OWL.inverseOf, inverse) in ontology
    assert (inverse, RDF.type, OWL.ObjectProperty) in ontology


# ---------------------------------------------------------------------------
# SHACL validation
# ---------------------------------------------------------------------------


def build_conforming_graph() -> Graph:
    """A tiny, fully synthetic instance graph that satisfies every shape."""
    g = Graph()
    g.bind("med", MED)
    g.bind("ex", EX)

    g.add((EX.site1, RDF.type, MED.HospitalSite))

    g.add((EX.fse1, RDF.type, MED.FieldServiceEngineer))

    g.add((EX.system1, RDF.type, MED.ProductSystem))
    g.add((EX.system1, MED.serialNumber, Literal("SN-104233")))
    g.add((EX.system1, MED.installedAt, EX.site1))

    g.add((EX.part1, RDF.type, MED.Part))
    g.add((EX.part1, MED.partOf, EX.system1))
    g.add((EX.part1, MED.criticality, Literal("high")))

    g.add((EX.incident1, RDF.type, MED.Incident))
    g.add((EX.incident1, MED.severity, Literal("major")))
    g.add((EX.incident1, MED.affects, EX.system1))

    g.add((EX.wo1, RDF.type, MED.WorkOrder))
    g.add((EX.wo1, MED.status, Literal("open")))
    g.add((EX.wo1, MED.assignedTo, EX.fse1))
    g.add((EX.wo1, MED.addresses, EX.incident1))

    g.add((EX.article1, RDF.type, MED.KnowledgeArticle))
    g.add((EX.article1, MED.title, Literal("Recalibrating the imaging gantry")))
    g.add((EX.article1, MED.publishedOn, Literal("2026-01-15", datatype=XSD.date)))
    g.add((EX.article1, MED.documents, EX.part1))

    g.add((EX.proc1, RDF.type, MED.ServiceProcedure))
    g.add((EX.proc1, MED.title, Literal("Inspect the gantry bearing")))
    g.add((EX.proc1, MED.appliesTo, EX.part1))
    return g


def test_conforming_data_passes_shacl(shapes: Graph) -> None:
    conforms, _, report_text = validate(build_conforming_graph(), shacl_graph=shapes)
    assert conforms is True, report_text


def test_invalid_status_fails_shacl_on_status(shapes: Graph) -> None:
    data = build_conforming_graph()
    data.set((EX.wo1, MED.status, Literal("banana")))

    conforms, results, report_text = validate(data, shacl_graph=shapes)

    assert conforms is False
    violations = list(results.subjects(RDF.type, SH.ValidationResult))
    assert len(violations) == 1, report_text
    violation = violations[0]
    assert results.value(violation, SH.resultPath) == MED.status
    assert results.value(violation, SH.focusNode) == EX.wo1
    assert "status" in report_text


def _violation_paths(data: Graph, shapes: Graph) -> set:
    conforms, results, _ = validate(data, shacl_graph=shapes)
    assert conforms is False
    return {results.value(v, SH.resultPath) for v in results.subjects(RDF.type, SH.ValidationResult)}


def test_article_documenting_a_whole_system_fails_shacl(shapes: Graph) -> None:
    data = build_conforming_graph()
    data.set((EX.article1, MED.documents, EX.system1))
    assert _violation_paths(data, shapes) == {MED.documents}


def test_article_documenting_two_parts_fails_shacl(shapes: Graph) -> None:
    data = build_conforming_graph()
    data.add((EX.part2, RDF.type, MED.Part))
    data.add((EX.part2, MED.partOf, EX.system1))
    data.add((EX.article1, MED.documents, EX.part2))
    assert _violation_paths(data, shapes) == {MED.documents}


def test_procedure_without_applicability_fails_shacl(shapes: Graph) -> None:
    data = build_conforming_graph()
    data.remove((EX.proc1, MED.appliesTo, None))
    assert _violation_paths(data, shapes) == {MED.appliesTo}
