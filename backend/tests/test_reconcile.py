"""Source reconciliation and API readiness, with controlled faults (offline: no Snowflake, no LLM).

Each fault is injected into an in-memory SQLite copy of the seed-42 rows, so the
real read path (explicit-column SELECTs through repository._select) is exercised.
"""

from __future__ import annotations

import copy
import json

import pytest
from fastapi.testclient import TestClient

from medgraph import manifest as mf
from medgraph import reconcile
from medgraph.api import readiness as readiness_module
from medgraph.api.app import app
from medgraph.api.readiness import Readiness
from medgraph.offline_db import SnapshotConnection
from medgraph.reconcile import MISMATCH, READY, UNAVAILABLE, UNVERIFIED, verify
from medgraph.synthetic_data import generate_dataset


@pytest.fixture(scope="module")
def expected():
    manifest = mf.load_expected_manifest()
    assert manifest is not None, "data/manifests/medgraph-v1-seed42.json is missing"
    return manifest


def source(seed: int = 42) -> SnapshotConnection:
    return SnapshotConnection(seed)


def check(conn, manifest=None, src: str = "offline"):
    """Verify ``conn`` against ``manifest`` (default: the committed one)."""
    load = mf.load_expected_manifest if manifest is None else (lambda: manifest)
    return verify(src, connect=lambda _s: conn, load_manifest=load)


def sql(conn: SnapshotConnection, statement: str, params=()) -> None:
    conn._db.execute(statement, params)


# --- Content reconciliation ---------------------------------------------------------


def test_matching_source_is_ready_and_yields_the_expected_graph(expected):
    result = check(source())
    assert result.status == READY and result.reasons == []
    assert result.found_fingerprint == expected["content"]["fingerprint"]
    assert mf.graph_identity(*result.graph)["fingerprint"] == expected["reasoning"]["fingerprint"]
    assert all(t["match"] for t in result.tables.values()) and len(result.tables) == len(mf.SCHEMA)


def test_other_dataset_version_is_a_mismatch_and_is_named_when_known(monkeypatch):
    other = mf.content_identity(generate_dataset(7))["fingerprint"]
    result = check(source(7))
    assert result.status == MISMATCH and result.graph is None
    assert result.reasons[0].startswith("source holds an unknown dataset, expected v1")
    monkeypatch.setitem(reconcile.KNOWN_DATASETS, other, "test-dataset-x")
    result = check(source(7))
    assert result.reasons[0].startswith("source holds dataset test-dataset-x, expected v1")
    assert result.public()["found"] == {"fingerprint": other, "known_as": "test-dataset-x"}


def test_one_changed_attribute_changes_the_fingerprint():
    conn = source()
    sql(conn, "UPDATE KNOWLEDGE_ARTICLES SET title = title || '.' WHERE article_id = 'KA-001'")
    result = check(conn)
    assert result.status == MISMATCH
    detail = result.tables["KNOWLEDGE_ARTICLES"]
    assert detail["changed"] == ["KA-001"] and not detail["missing"] and not detail["unexpected"]
    assert "KNOWLEDGE_ARTICLES: 1 changed (same row count)" in result.reasons


def test_equal_counts_with_different_contents_are_detected():
    """Row counts alone would call this source correct."""
    conn = source()
    sql(conn, "UPDATE WORK_ORDERS SET status = 'CLOSED' WHERE status <> 'CLOSED'")
    sql(conn, "UPDATE INCIDENTS SET created_at = '2020-01-01 00:00:00'")
    result = check(conn)
    assert result.status == MISMATCH
    for table in ("WORK_ORDERS", "INCIDENTS"):
        assert result.tables[table]["expected_rows"] == result.tables[table]["found_rows"]
        assert result.tables[table]["counts"]["changed"] > 0
        assert any(r.startswith(f"{table}:") and r.endswith("(same row count)") for r in result.reasons)


def test_changed_relationship_endpoint_is_detected():
    conn = source()
    sql(conn, "UPDATE ENTITY_RELATIONSHIPS SET target_id = 'PART-0002' "
              "WHERE source_id = 'PART-0004' AND target_id = 'PART-0005' AND relationship_code = 'DEPENDS_ON'")
    detail = check(conn).tables["ENTITY_RELATIONSHIPS"]
    assert detail["missing"] == ["DEPENDS_ON:Part/PART-0004->Part/PART-0005"]
    assert detail["unexpected"] == ["DEPENDS_ON:Part/PART-0004->Part/PART-0002"]


class _ReversedConnection:
    """A source that ignores ORDER BY and returns rows (and columns) in reverse order."""

    def __init__(self, inner):
        self.inner = inner

    def cursor(self, *_a):
        cursor = self.inner.cursor()
        fetch = cursor.fetchall
        cursor.fetchall = lambda: [dict(reversed(list(r.items()))) for r in reversed(fetch())]
        return cursor

    def close(self):
        pass


def test_row_and_column_order_do_not_matter(expected):
    result = check(_ReversedConnection(source()))
    assert result.status == READY
    assert result.found_fingerprint == expected["content"]["fingerprint"]


def test_missing_records_are_listed():
    conn = source()
    sql(conn, "DELETE FROM PARTS WHERE part_id IN ('PART-0044', 'PART-0045')")
    result = check(conn)
    assert result.status == MISMATCH
    assert result.tables["PARTS"]["missing"] == ["PART-0044", "PART-0045"]
    assert "PARTS: 2 missing" in result.reasons


def test_unexpected_records_are_listed():
    conn = source()
    sql(conn, "INSERT INTO DEPARTMENTS (department_id, name) VALUES ('DEPT-099', 'Extra')")
    result = check(conn)
    assert result.status == MISMATCH
    assert result.tables["DEPARTMENTS"]["unexpected"] == ["DEPT-099"]


def test_mixed_versions_are_rejected_even_when_most_tables_match():
    """Some tables from one dataset and some from another never count as either."""
    conn = source()
    sql(conn, "DELETE FROM ENTITY_RELATIONSHIPS")
    rows = generate_dataset(7)["ENTITY_RELATIONSHIPS"]
    conn._db.executemany(
        "INSERT INTO ENTITY_RELATIONSHIPS (source_id, source_class, relationship_code, target_id, target_class) "
        "VALUES (?, ?, ?, ?, ?)",
        [(r["source_id"], r["source_class"], r["relationship_code"], r["target_id"], r["target_class"]) for r in rows],
    )
    result = check(conn)
    assert result.status == MISMATCH and result.graph is None
    assert [t for t, d in result.tables.items() if not d["match"]] == ["ENTITY_RELATIONSHIPS"]


def test_a_row_contract_violation_is_a_mismatch_not_a_crash():
    conn = source()
    sql(conn, "UPDATE INCIDENTS SET created_at = 'not a time' WHERE incident_id = 'INC-0001'")
    result = check(conn)
    assert result.status == MISMATCH
    assert result.reasons[0].startswith("row contract violated")


# --- Missing or unusable metadata ----------------------------------------------------


def test_missing_expected_manifest_is_unverified():
    result = verify("offline", connect=lambda _s: source(), load_manifest=lambda: None)
    assert result.status == UNVERIFIED and result.graph is None
    assert result.reasons == ["expected manifest is missing"]


def test_malformed_expected_manifest_is_unverified(tmp_path):
    bad = tmp_path / "m.json"
    bad.write_text('{"manifest_format": 1}')
    result = verify("offline", connect=lambda _s: source(), load_manifest=lambda: mf.load_expected_manifest(bad))
    assert result.status == UNVERIFIED


def test_invalid_source_setting_is_unverified(monkeypatch):
    monkeypatch.setenv(reconcile.SOURCE_ENV, "somewhere-else")
    result = verify()
    assert result.status == UNVERIFIED and "MEDGRAPH_SOURCE must be one of" in result.reasons[0]


# --- Stale graph or snapshot ---------------------------------------------------------


def test_changed_ontology_means_a_stale_graph(expected):
    stale = copy.deepcopy(expected)
    stale["ontology"]["fingerprint"] = "0" * 64
    result = check(source(), stale)
    assert result.status == MISMATCH and "stale graph" in result.reasons[0] and result.graph is None


def test_changed_reasoner_profile_means_a_stale_graph(expected):
    stale = copy.deepcopy(expected)
    stale["reasoning"]["profile"] = "medgraph-reasoner/0"
    result = check(source(), stale)
    assert result.status == MISMATCH and "reasoner profile changed" in result.reasons[0]


def test_graph_that_differs_from_the_manifest_is_a_mismatch(expected):
    stale = copy.deepcopy(expected)
    stale["reasoning"]["fingerprint"] = "0" * 64
    stale["reasoning"]["inferred"] = 799
    result = check(source(), stale)
    assert result.status == MISMATCH and result.graph is None
    assert any("graph" in r for r in result.reasons)


def test_committed_snapshot_identity_matches_the_expected_manifest(expected):
    from medgraph.snapshot import DEFAULT_OUT

    snap = json.loads((DEFAULT_OUT / "manifest.json").read_text(encoding="utf-8"))
    assert {k: snap["dataset"][k] for k in mf.identity_summary(expected)} == mf.identity_summary(expected)
    assert snap["graph"] == {k: expected["reasoning"][k] for k in ("asserted", "inferred", "by_rule")}


def test_snapshot_build_refuses_a_graph_that_differs_from_the_manifest(monkeypatch, expected):
    from medgraph import snapshot

    stale = copy.deepcopy(expected)
    stale["reasoning"]["fingerprint"] = "0" * 64
    monkeypatch.setattr(mf, "load_expected_manifest", lambda *_: stale)
    with pytest.raises(RuntimeError, match="differs from the expected manifest"):
        snapshot.build_snapshot()


# --- Source availability and modes ---------------------------------------------------


def test_unreadable_source_is_unavailable_without_its_error_text():
    def refuse(_source):
        raise RuntimeError("login failed: user=someone password=hunter2 host=acct.example.invalid")

    result = verify("snowflake", connect=refuse)
    assert result.status == UNAVAILABLE and result.graph is None
    text = json.dumps(result.detail())
    assert "RuntimeError" in text
    for secret in ("hunter2", "someone", "acct.example.invalid", "login failed"):
        assert secret not in text


def test_snowflake_mode_uses_the_same_read_and_check_path():
    """Live mode is the same code: given the expected rows it is ready."""
    result = check(source(), src="snowflake")
    assert (result.status, result.source) == (READY, "snowflake")


def test_offline_mode_is_ready_from_configuration(monkeypatch):
    monkeypatch.setenv(reconcile.SOURCE_ENV, "offline")
    result = verify()
    assert (result.status, result.source) == (READY, "offline")


def test_verification_only_reads(monkeypatch):
    """No write statement is ever issued while verifying."""
    statements = []
    conn = source()
    real = conn.cursor

    def recording_cursor(*_a):
        cursor = real()
        execute = cursor.execute
        cursor.execute = lambda text, params=(): statements.append(text) or execute(text, params)
        return cursor

    conn.cursor = recording_cursor
    assert check(conn).status == READY
    assert statements and all(s.lstrip().upper().startswith("SELECT") for s in statements)


# --- Proof integrity -----------------------------------------------------------------


def test_verified_graph_proofs_are_sound_and_keep_the_demo_chain():
    from rdflib import RDF

    from medgraph.graph.build_graph import MED, instance_iri

    asserted, inferred, proofs = check(source()).graph
    known = set(asserted) | set(inferred)
    for proof in proofs:
        assert proof["inferred"] in inferred
        assert all(t in known for t in proof["from"])
    p4, p5, p1 = (instance_iri("Part", f"PART-000{n}") for n in (4, 5, 1))
    chain = [p for p in proofs if p["inferred"] == (p4, MED.dependsOn, p1)]
    assert len(chain) == 1 and chain[0]["rule"] == "R1"
    assert set(chain[0]["from"]) == {(p4, MED.dependsOn, p5), (p5, MED.dependsOn, p1)}
    assert (instance_iri("FieldServiceEngineer", "FSE-001"), RDF.type, MED.Person) in inferred


# --- Readiness state: when verification runs again -----------------------------------


class _Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def _fake(status):
    return reconcile.Verification(status, "offline", "2026-01-01T00:00:00+00:00", ["r"] if status != READY else [])


def test_a_failed_verification_is_retried_only_after_the_interval():
    calls, clock = [], _Clock()
    state = Readiness(verify=lambda: calls.append(1) or _fake(UNAVAILABLE), clock=clock, retry_s=30)
    state.check()
    state.check()
    assert len(calls) == 1
    clock.now = 31
    state.check()
    assert len(calls) == 2


def test_a_ready_verification_is_kept_until_forced():
    calls, clock = [], _Clock()
    state = Readiness(verify=lambda: calls.append(1) or _fake(READY), clock=clock, retry_s=30)
    state.check()
    clock.now = 10_000
    state.check()
    assert len(calls) == 1
    state.check(force=True)
    assert len(calls) == 2


def test_a_source_that_recovers_is_picked_up_without_a_restart():
    results, clock = [_fake(UNAVAILABLE), _fake(READY)], _Clock()
    state = Readiness(verify=lambda: results.pop(0), clock=clock, retry_s=30)
    assert state.check().status == UNAVAILABLE
    clock.now = 30
    assert state.check().status == READY


# --- API semantics -------------------------------------------------------------------


@pytest.fixture
def api(monkeypatch):
    """Point the API's readiness state at a given verification function."""

    def use(fn):
        monkeypatch.setattr(readiness_module.STATE, "_verify", fn)
        readiness_module.STATE.reset()
        return TestClient(app)

    yield use
    readiness_module.STATE.reset()


KNOWLEDGE_REQUESTS = [
    ("get", "/entities/Part", None),
    ("get", "/entities/Part/PART-0004", None),
    ("get", "/search?q=pump", None),
    ("get", "/reason/Part/PART-0004", None),
    ("post", "/agent", {"question": "What does PART-0004 depend on?"}),
]


@pytest.mark.parametrize("status", [MISMATCH, UNAVAILABLE, UNVERIFIED])
def test_knowledge_endpoints_fail_closed_while_health_stays_up(api, monkeypatch, status):
    from medgraph.agent import agent as agent_module

    def boom(*_a, **_k):
        raise AssertionError("the agent must not run when the source is not verified")

    monkeypatch.setattr(agent_module, "answer", boom)
    client = api(lambda: _fake(status))
    for method, path, body in KNOWLEDGE_REQUESTS:
        response = client.post(path, json=body) if method == "post" else client.get(path)
        assert response.status_code == 503, path
        assert response.json()["readiness"] == status
        assert "not ready" in response.json()["detail"]
    assert client.get("/health").json() == {"status": "ok"}
    ready = client.get("/ready")
    assert ready.status_code == 503
    assert ready.json()["status"] == status and ready.json()["graph"] == {"ready": False}


def test_ready_source_serves_and_reports_identity(api, expected):
    client = api(lambda: check(source()))
    assert client.get("/entities/Part/PART-0004").status_code == 200
    response = client.get("/ready")
    body = response.json()
    assert response.status_code == 200 and body["status"] == "ready"
    assert body["dataset"] == mf.identity_summary(expected)
    assert body["found"]["fingerprint"] == expected["content"]["fingerprint"]
    assert body["graph"] == {"ready": True, "asserted": 854, "inferred": 800,
                             "fingerprint": expected["reasoning"]["fingerprint"]}
    assert body["validation"]["status"] == "passed"
    assert set(body["agent_runtime"]) == {"provider", "model", "status"}


def test_startup_verifies_before_serving(api):
    calls = []
    client = api(lambda: calls.append(1) or check(source()))
    with client:
        assert len(calls) == 1
        client.get("/entities/Part")
    assert len(calls) == 1


def test_ready_exposes_no_secrets_or_connection_details(api, monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9/private-llm-path")
    monkeypatch.setenv("LLM_API_KEY", "sk-test-not-a-real-key")

    def refuse(_source):
        raise ConnectionError("account=acct-123 user=svc password=hunter2 warehouse=WH")

    client = api(lambda: verify("snowflake", connect=refuse))
    text = client.get("/ready").text
    for secret in ("hunter2", "acct-123", "svc", "password", "private-llm-path", "127.0.0.1",
                   "sk-test", "Traceback", "warehouse="):
        assert secret not in text
    assert json.loads(text)["status"] == UNAVAILABLE
    assert json.loads(text)["source_available"] is False


def test_no_automatic_fallback_to_offline_when_snowflake_is_down(api):
    def refuse(_source):
        raise OSError("network down")

    client = api(lambda: verify("snowflake", connect=refuse))
    assert client.get("/entities/Part").status_code == 503
    assert client.get("/ready").json()["mode"] == "snowflake"
