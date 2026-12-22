"""API tests.

Unit tests run offline (the reasoning endpoint uses the local graph).
Snowflake-backed tests are live integration tests: they are skipped unless
MEDGRAPH_SNOWFLAKE_IT=1, and every one has "live" in its name so
``-k "live or snowflake"`` selects exactly them.
"""

import os

import pytest
from fastapi.testclient import TestClient

from medgraph.api import repository
from medgraph.api.app import app
from medgraph.synthetic_data import ROW_COUNTS

client = TestClient(app)

live = pytest.mark.skipif(
    os.environ.get("MEDGRAPH_SNOWFLAKE_IT") != "1",
    reason="live Snowflake test: set MEDGRAPH_SNOWFLAKE_IT=1 to run",
)

CLASS_TABLE_COUNTS = {
    "Department": ROW_COUNTS["DEPARTMENTS"],
    "HospitalSite": ROW_COUNTS["HOSPITAL_SITES"],
    "FieldServiceEngineer": ROW_COUNTS["FIELD_SERVICE_ENGINEERS"],
    "ProductSystem": ROW_COUNTS["PRODUCT_SYSTEMS"],
    "Part": ROW_COUNTS["PARTS"],
    "ServiceProcedure": ROW_COUNTS["SERVICE_PROCEDURES"],
    "KnowledgeArticle": ROW_COUNTS["KNOWLEDGE_ARTICLES"],
    "Incident": ROW_COUNTS["INCIDENTS"],
    "WorkOrder": ROW_COUNTS["WORK_ORDERS"],
}


def inferred_index(body):
    return {(f["triple"]["s"], f["triple"]["p"], f["triple"]["o"]): f for f in body["inferred"]}


# --- Unit: health, CORS, validation --------------------------------------------


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cors_allows_only_local_web_app():
    ok = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    other = client.get("/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in other.headers


@pytest.mark.parametrize("path", [
    "/reason/Spaceship/FSE-001",
    "/entities/Spaceship",
    "/entities/Spaceship/FSE-001",
])
def test_unknown_class_is_400(path):
    response = client.get(path)
    assert response.status_code == 400
    assert "Unknown class" in response.json()["detail"]


def test_malformed_entity_id_is_422():
    assert client.get("/reason/Part/part-1").status_code == 422
    assert client.get("/reason/Part/PART_0001").status_code == 422


def test_search_requires_query():
    assert client.get("/search").status_code == 422
    assert client.get("/search?q=").status_code == 422


def test_repository_refuses_non_select():
    with pytest.raises(ValueError, match="SELECT"):
        repository._select("DELETE FROM X", conn=None)


def test_like_escaping():
    assert repository._escape_like("50%_off!") == "50!%!_off!!"


class FakeConn:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def test_api_connection_uses_reader_role_without_secondary_roles(monkeypatch):
    calls = []
    conn = FakeConn()
    monkeypatch.delenv("SNOWFLAKE_API_ROLE", raising=False)
    monkeypatch.setattr(repository, "connect", lambda role=None: calls.append(("connect", role)) or conn)
    monkeypatch.setattr(repository, "run_query",
                        lambda sql, params=None, conn=None: calls.append(("sql", sql)) or [])
    assert repository.open_api_connection() is conn
    assert calls == [("connect", "MEDGRAPH_READER"), ("sql", "USE SECONDARY ROLES NONE")]


def test_api_role_env_override(monkeypatch):
    monkeypatch.setenv("SNOWFLAKE_API_ROLE", "SOME_OTHER_READER")
    assert repository.api_role() == "SOME_OTHER_READER"


def test_api_connection_closes_if_secondary_roles_cannot_be_disabled(monkeypatch):
    conn = FakeConn()
    monkeypatch.setattr(repository, "connect", lambda role=None: conn)

    def fail(sql, params=None, conn=None):
        raise RuntimeError("cannot disable secondary roles")

    monkeypatch.setattr(repository, "run_query", fail)
    with pytest.raises(RuntimeError):
        repository.open_api_connection()
    assert conn.closed


# --- Unit: reasoning endpoint (local graph, no Snowflake) ----------------------


def test_reason_engineer_infers_person_and_business_entity():
    response = client.get("/reason/FieldServiceEngineer/FSE-001")
    assert response.status_code == 200
    body = response.json()
    assert body["entity"] == "id:FieldServiceEngineer/FSE-001"
    asserted_type = {"s": "id:FieldServiceEngineer/FSE-001", "p": "rdf:type",
                     "o": "med:FieldServiceEngineer"}
    assert asserted_type in body["asserted"]

    facts = inferred_index(body)
    person = facts[("id:FieldServiceEngineer/FSE-001", "rdf:type", "med:Person")]
    entity = facts[("id:FieldServiceEngineer/FSE-001", "rdf:type", "med:BusinessEntity")]
    for fact in (person, entity):
        assert fact["rule"] == "R3"
        assert fact["from"] == [asserted_type]
    assert entity["axioms"] == [
        {"s": "med:FieldServiceEngineer", "p": "rdfs:subClassOf", "o": "med:Person"},
        {"s": "med:Person", "p": "rdfs:subClassOf", "o": "med:BusinessEntity"},
    ]


def test_reason_part_returns_transitive_dependency_with_r1_proof():
    # Asserted chain (seed 42): PART-0002 -> PART-0004 -> PART-0005 -> PART-0001
    response = client.get("/reason/Part/PART-0002")
    assert response.status_code == 200
    fact = inferred_index(response.json())[
        ("id:Part/PART-0002", "med:dependsOn", "id:Part/PART-0001")
    ]
    assert fact["rule"] == "R1"
    assert fact["from"] == [
        {"s": "id:Part/PART-0002", "p": "med:dependsOn", "o": "id:Part/PART-0004"},
        {"s": "id:Part/PART-0004", "p": "med:dependsOn", "o": "id:Part/PART-0005"},
        {"s": "id:Part/PART-0005", "p": "med:dependsOn", "o": "id:Part/PART-0001"},
    ]


def test_reason_literals_render_with_types():
    body = client.get("/reason/KnowledgeArticle/KA-001").json()
    published = [t for t in body["asserted"] if t["p"] == "med:publishedOn"]
    assert published == [{"s": "id:KnowledgeArticle/KA-001", "p": "med:publishedOn",
                          "o": '"2025-01-25"^^xsd:date'}]


def test_reason_missing_entity_is_404():
    response = client.get("/reason/Part/PART-9999")
    assert response.status_code == 404


def test_reason_wrong_class_for_id_is_404():
    assert client.get("/reason/Part/FSE-001").status_code == 404


# --- Live integration: Snowflake-backed endpoints ------------------------------


@live
@pytest.mark.parametrize("class_name,expected", CLASS_TABLE_COUNTS.items())
def test_live_snowflake_list_entities_counts(class_name, expected):
    response = client.get(f"/entities/{class_name}", params={"limit": 500})
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == expected
    assert all(r["class"] == class_name and r["id"] and r["label"] for r in rows)


@live
def test_live_snowflake_list_entities_respects_limit():
    rows = client.get("/entities/WorkOrder", params={"limit": 5}).json()
    assert [r["id"] for r in rows] == ["WO-0001", "WO-0002", "WO-0003", "WO-0004", "WO-0005"]


@live
def test_live_snowflake_get_entity_resolves_relationships():
    response = client.get("/entities/Part/PART-0001")
    assert response.status_code == 200
    body = response.json()
    assert body["entity"]["id"] == "PART-0001"
    assert body["entity"]["part_of_system_id"] == "SYS-001"
    rels = {(r["direction"], r["predicate"], r["class"], r["id"]) for r in body["relationships"]}
    assert ("outgoing", "med:partOf", "ProductSystem", "SYS-001") in rels
    assert ("incoming", "med:dependsOn", "Part", "PART-0005") in rels


@live
def test_live_snowflake_get_entity_missing_is_404():
    assert client.get("/entities/Part/PART-9999").status_code == 404


@live
def test_live_snowflake_search_is_case_insensitive():
    rows = client.get("/search", params={"q": "qUiLLbRoOk"}).json()
    assert {"id": "SITE-001", "class": "HospitalSite",
            "label": "Quillbrook Regional Medical Center"} in rows


@live
def test_live_snowflake_api_connection_is_read_only():
    from snowflake.connector.errors import ProgrammingError

    from medgraph.snowflake_client import run_query

    conn = repository.open_api_connection()
    try:
        row = run_query("SELECT CURRENT_ROLE() AS R, CURRENT_SECONDARY_ROLES() AS SR", conn=conn)[0]
        assert row["R"] == "MEDGRAPH_READER"
        assert '"roles":""' in row["SR"].replace(" ", "")
        assert run_query("SELECT COUNT(*) AS N FROM MEDGRAPH_DB.CORE.PARTS", conn=conn)[0]["N"] == 45
        # Zero-row write: harmless even if a grant were wrong, but must be refused.
        with pytest.raises(ProgrammingError, match="access control"):
            run_query("DELETE FROM MEDGRAPH_DB.CORE.DEPARTMENTS WHERE 1=0", conn=conn)
    finally:
        conn.close()


@live
def test_live_snowflake_search_wildcards_are_literal():
    assert client.get("/search", params={"q": "%"}).json() == []
    assert client.get("/search", params={"q": "_"}).json() == []
