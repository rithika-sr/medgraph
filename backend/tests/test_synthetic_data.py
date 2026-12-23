"""Offline tests for the synthetic data generator (no Snowflake)."""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from pyshacl import validate
from rdflib import Graph, Literal, Namespace
from rdflib.namespace import RDF, XSD

from medgraph.synthetic_data import (
    CRITICALITIES,
    EDGE_COUNTS,
    ROW_COUNTS,
    SEVERITIES,
    STALE_AFTER_DAYS,
    STATUSES,
    generate_dataset,
)

SHAPES_FILE = Path(__file__).resolve().parents[2] / "ontology" / "shapes.ttl"
MED = Namespace("https://medgraph.dev/ontology#")
DATA = Namespace("https://medgraph.dev/data/")

PRIMARY_KEYS = {
    "DEPARTMENTS": ("department_id", r"^DEPT-\d{3}$"),
    "HOSPITAL_SITES": ("site_id", r"^SITE-\d{3}$"),
    "FIELD_SERVICE_ENGINEERS": ("engineer_id", r"^FSE-\d{3}$"),
    "PRODUCT_SYSTEMS": ("system_id", r"^SYS-\d{3}$"),
    "PARTS": ("part_id", r"^PART-\d{4}$"),
    "SERVICE_PROCEDURES": ("procedure_id", r"^PROC-\d{3}$"),
    "KNOWLEDGE_ARTICLES": ("article_id", r"^KA-\d{3}$"),
    "INCIDENTS": ("incident_id", r"^INC-\d{4}$"),
    "WORK_ORDERS": ("work_order_id", r"^WO-\d{4}$"),
}

# (child table, fk column, parent table)
FOREIGN_KEYS = (
    ("FIELD_SERVICE_ENGINEERS", "employed_by_department_id", "DEPARTMENTS"),
    ("PRODUCT_SYSTEMS", "installed_at_site_id", "HOSPITAL_SITES"),
    ("PARTS", "part_of_system_id", "PRODUCT_SYSTEMS"),
    ("WORK_ORDERS", "assigned_to_engineer_id", "FIELD_SERVICE_ENGINEERS"),
    ("WORK_ORDERS", "addresses_incident_id", "INCIDENTS"),
)

CLASS_TABLE = {
    "Part": "PARTS",
    "ProductSystem": "PRODUCT_SYSTEMS",
    "KnowledgeArticle": "KNOWLEDGE_ARTICLES",
    "ServiceProcedure": "SERVICE_PROCEDURES",
}


@pytest.fixture(scope="module")
def data():
    return generate_dataset(seed=42)


def ids(data, table):
    col = PRIMARY_KEYS[table][0]
    return {row[col] for row in data[table]}


def edges(data, code):
    return [
        (r["source_id"], r["target_id"])
        for r in data["ENTITY_RELATIONSHIPS"]
        if r["relationship_code"] == code
    ]


def has_cycle(edge_list):
    graph = {}
    for a, b in edge_list:
        graph.setdefault(a, []).append(b)
    WHITE, GREY, BLACK = 0, 1, 2
    color = {}

    def visit(node):
        color[node] = GREY
        for nxt in graph.get(node, []):
            state = color.get(nxt, WHITE)
            if state == GREY or (state == WHITE and visit(nxt)):
                return True
        color[node] = BLACK
        return False

    return any(color.get(n, WHITE) == WHITE and visit(n) for n in list(graph))


def longest_path_edges(edge_list):
    """Longest path length (in edges) of a DAG."""
    graph = {}
    for a, b in edge_list:
        graph.setdefault(a, []).append(b)
    memo = {}

    def depth(node):
        if node not in memo:
            memo[node] = max((1 + depth(n) for n in graph.get(node, [])), default=0)
        return memo[node]

    return max((depth(n) for n in graph), default=0)


# --- Counts and determinism -------------------------------------------------


@pytest.mark.parametrize("table,expected", ROW_COUNTS.items())
def test_row_counts(data, table, expected):
    assert len(data[table]) == expected


@pytest.mark.parametrize("code,expected", EDGE_COUNTS.items())
def test_edge_counts(data, code, expected):
    assert len(edges(data, code)) == expected


def test_same_seed_is_identical():
    assert generate_dataset(seed=42) == generate_dataset(seed=42)


def test_different_seed_differs():
    assert generate_dataset(seed=42) != generate_dataset(seed=7)


# --- Keys -------------------------------------------------------------------


@pytest.mark.parametrize("table", PRIMARY_KEYS)
def test_primary_keys_unique_and_well_formed(data, table):
    col, pattern = PRIMARY_KEYS[table]
    values = [row[col] for row in data[table]]
    assert len(values) == len(set(values)), f"duplicate {col}"
    assert all(re.match(pattern, v) for v in values), f"bad {col} format"


@pytest.mark.parametrize("child,column,parent", FOREIGN_KEYS)
def test_foreign_keys_resolve(data, child, column, parent):
    parent_ids = ids(data, parent)
    missing = {row[column] for row in data[child]} - parent_ids
    assert not missing, f"{child}.{column} -> {parent} missing {missing}"


def test_incident_equipment_resolves_by_class(data):
    for row in data["INCIDENTS"]:
        cls = row["affects_equipment_class"]
        assert cls in ("Part", "ProductSystem")
        assert row["affects_equipment_id"] in ids(data, CLASS_TABLE[cls])


def test_relationship_endpoints_resolve_by_class(data):
    expected = {
        "DEPENDS_ON": ({"Part"}, {"Part"}),
        "SUPERSEDES": ({"KnowledgeArticle"}, {"KnowledgeArticle"}),
        "DOCUMENTS": ({"KnowledgeArticle"}, {"Part"}),
        "APPLIES_TO": ({"ServiceProcedure"}, {"Part"}),
    }
    pairs = set()
    for r in data["ENTITY_RELATIONSHIPS"]:
        src_ok, tgt_ok = expected[r["relationship_code"]]
        assert r["source_class"] in src_ok and r["target_class"] in tgt_ok, r
        assert r["source_id"] in ids(data, CLASS_TABLE[r["source_class"]]), r
        assert r["target_id"] in ids(data, CLASS_TABLE[r["target_class"]]), r
        assert r["source_id"] != r["target_id"], r
        key = (r["relationship_code"], r["source_id"], r["target_id"])
        assert key not in pairs, f"duplicate edge {key}"
        pairs.add(key)


# --- Value domains ------------------------------------------------------------


def test_enum_values_in_range(data):
    assert {r["criticality"] for r in data["PARTS"]} <= set(CRITICALITIES)
    assert {r["severity"] for r in data["INCIDENTS"]} <= set(SEVERITIES)
    assert {r["status"] for r in data["WORK_ORDERS"]} <= set(STATUSES)


def test_serial_numbers_match_pattern_and_are_unique(data):
    serials = [r["serial_number"] for r in data["PRODUCT_SYSTEMS"]]
    assert all(re.fullmatch(r"SN-[0-9]{6}", s) for s in serials), serials
    assert len(serials) == len(set(serials))


def test_work_orders_created_after_their_incident(data):
    incident_time = {r["incident_id"]: r["created_at"] for r in data["INCIDENTS"]}
    for wo in data["WORK_ORDERS"]:
        assert wo["created_at"] > incident_time[wo["addresses_incident_id"]], wo


def test_work_orders_on_stale_incidents_are_closed(data):
    incidents = {r["incident_id"]: r for r in data["INCIDENTS"]}
    cutoff = max(r["created_at"] for r in data["INCIDENTS"]) - timedelta(days=STALE_AFTER_DAYS)
    stale = [
        wo for wo in data["WORK_ORDERS"]
        if incidents[wo["addresses_incident_id"]]["created_at"] < cutoff
    ]
    assert stale, "expected some work orders on stale incidents"
    assert {wo["status"] for wo in stale} == {"closed"}
    # recent work orders still have a mix of statuses
    assert {wo["status"] for wo in data["WORK_ORDERS"]} == set(STATUSES)


def test_date_spreads(data):
    published = [r["published_on"] for r in data["KNOWLEDGE_ARTICLES"]]
    created = [r["created_at"] for r in data["INCIDENTS"]]
    assert (max(published) - min(published)).days >= 600  # ~2 years
    assert (max(created) - min(created)).days >= 300  # ~1 year


# --- Graph shape --------------------------------------------------------------


@pytest.mark.parametrize("code", ["DEPENDS_ON", "SUPERSEDES"])
def test_no_cycles(data, code):
    assert not has_cycle(edges(data, code))


@pytest.mark.parametrize("code", ["DEPENDS_ON", "SUPERSEDES"])
def test_has_chain_of_depth_three(data, code):
    assert longest_path_edges(edges(data, code)) >= 3


def test_cycle_detector_detects_cycles():
    assert has_cycle([("A", "B"), ("B", "C"), ("C", "A")])
    assert not has_cycle([("A", "B"), ("B", "C"), ("A", "C")])


# --- Ontology conformance -----------------------------------------------------


def to_rdf(data) -> Graph:
    g = Graph()
    for r in data["DEPARTMENTS"]:
        g.add((DATA[r["department_id"]], RDF.type, MED.Department))
    for r in data["HOSPITAL_SITES"]:
        g.add((DATA[r["site_id"]], RDF.type, MED.HospitalSite))
    for r in data["FIELD_SERVICE_ENGINEERS"]:
        s = DATA[r["engineer_id"]]
        g.add((s, RDF.type, MED.FieldServiceEngineer))
        g.add((s, MED.employedBy, DATA[r["employed_by_department_id"]]))
    for r in data["PRODUCT_SYSTEMS"]:
        s = DATA[r["system_id"]]
        g.add((s, RDF.type, MED.ProductSystem))
        g.add((s, MED.serialNumber, Literal(r["serial_number"])))
        g.add((s, MED.installedAt, DATA[r["installed_at_site_id"]]))
    for r in data["PARTS"]:
        s = DATA[r["part_id"]]
        g.add((s, RDF.type, MED.Part))
        g.add((s, MED.criticality, Literal(r["criticality"])))
        g.add((s, MED.partOf, DATA[r["part_of_system_id"]]))
    for r in data["SERVICE_PROCEDURES"]:
        s = DATA[r["procedure_id"]]
        g.add((s, RDF.type, MED.ServiceProcedure))
        g.add((s, MED.title, Literal(r["title"])))
    for r in data["KNOWLEDGE_ARTICLES"]:
        s = DATA[r["article_id"]]
        g.add((s, RDF.type, MED.KnowledgeArticle))
        g.add((s, MED.title, Literal(r["title"])))
        g.add((s, MED.publishedOn, Literal(r["published_on"], datatype=XSD.date)))
    for r in data["INCIDENTS"]:
        s = DATA[r["incident_id"]]
        g.add((s, RDF.type, MED.Incident))
        g.add((s, MED.severity, Literal(r["severity"])))
        g.add((s, MED.affects, DATA[r["affects_equipment_id"]]))
    for r in data["WORK_ORDERS"]:
        s = DATA[r["work_order_id"]]
        g.add((s, RDF.type, MED.WorkOrder))
        g.add((s, MED.status, Literal(r["status"])))
        g.add((s, MED.assignedTo, DATA[r["assigned_to_engineer_id"]]))
        g.add((s, MED.addresses, DATA[r["addresses_incident_id"]]))
    predicate = {"DEPENDS_ON": MED.dependsOn, "SUPERSEDES": MED.supersedes,
                 "DOCUMENTS": MED.documents, "APPLIES_TO": MED.appliesTo}
    for r in data["ENTITY_RELATIONSHIPS"]:
        g.add((DATA[r["source_id"]], predicate[r["relationship_code"]], DATA[r["target_id"]]))
    return g


def test_dataset_conforms_to_shacl_shapes(data):
    shapes = Graph().parse(SHAPES_FILE, format="turtle")
    conforms, _, report = validate(to_rdf(data), shacl_graph=shapes)
    assert conforms, report
