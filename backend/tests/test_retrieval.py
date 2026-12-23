"""Mission 05A: BM25 section retrieval and the search_knowledge tool (ADR 0008)."""

import pytest

from medgraph.agent import tools
from medgraph.agent.runner import ToolRunner
from medgraph.agent.tools import ToolArgumentError
from medgraph.understanding.retrieval import section_index, terms
from medgraph.verification.ledger import EvidenceLedger

search = tools.TOOLS["search_knowledge"]


@pytest.fixture(scope="module")
def index():
    return section_index()


def test_index_covers_every_section_of_every_article_and_procedure(index):
    docs = index.knowledge.documents
    assert len(docs) == 37
    assert {p.doc for p in index.passages} == set(docs)
    assert len(index.passages) == sum(len(d.sections) for d in docs.values())


def test_stems_and_stopwords():
    assert terms("The rings were replaced") == terms("ring replace")


def test_top_hit_for_a_symptom_description(index):
    hits = index.search("display keeps flickering", docs=None)
    assert (hits[0].passage.doc, hits[0].passage.section) == ("KA-017", "Symptom")


def test_scope_to_a_system_covers_documents_about_its_parts():
    result = search(query="calibration failure", entity_id="SYS-008")
    assert result["results"][0]["doc"] == "KA-024"
    assert all(any(a["id"].startswith("PART-004") for a in r["about"]) for r in result["results"])


def test_superseded_revisions_only_when_asked():
    current = search(query="gantry bearing interim workaround", entity_id="PART-0005")
    # Current documents about the gantry bearing: the newest article revision and two procedures.
    assert {r["doc"] for r in current["results"]} == {"KA-025", "PROC-005", "PROC-011"}
    every = search(query="gantry bearing interim workaround", entity_id="PART-0005", include_superseded=True)
    top = every["results"][0]
    assert top["doc"] == "KA-001" and top["version"] == {"current": False, "superseded_by": ["KA-008"],
                                                          "supersedes": [], "published_on": "2025-01-25"}


def test_results_are_bounded_and_carry_identity_location_score_and_fingerprint():
    result = search(query="replace the pump", limit=2)
    assert len(result["results"]) == 2 and result["truncated"] >= 1
    first = result["results"][0]
    assert {"doc", "class", "title", "score", "version", "about", "sections"} <= set(first)
    assert len(first["sections"]) <= tools.MAX_SECTIONS_PER_DOC
    assert {"section", "text", "score", "matched_terms", "fingerprint"} <= set(first["sections"][0])
    assert result["dataset"]["version"] == "v1" and result["index"] == "bm25-sections/1"
    assert "not evidence" in result["note"]


def test_document_type_filter():
    result = search(query="test and recertify", document_types=["ServiceProcedure"])
    assert result["results"] and all(r["class"] == "ServiceProcedure" for r in result["results"])


def test_returned_sections_are_exact_dataset_text(index):
    result = search(query="coolant flow", entity_id="PART-0002")
    for r in result["results"]:
        doc = index.knowledge.documents[r["doc"]]
        for sec in r["sections"]:
            assert doc.section(sec["section"]) == sec["text"]


# --- controlled failures -------------------------------------------------------------


@pytest.mark.parametrize("args, message", [
    ({"query": ""}, "at least 1 character"),
    ({"query": "   "}, "the query is empty"),
    ({"query": "x" * 201}, "at most 200 characters"),
    ({"query": "pump", "limit": 0}, "greater than or equal to 1"),
    ({"query": "pump", "limit": 11}, "less than or equal to 10"),
    ({"query": "pump", "document_types": ["Incident"]}, "document_types"),
    ({"query": "pump", "published_after": "2026-01-01"}, "Extra inputs are not permitted"),
    ({"query": "pump", "dataset_version": "v2"}, "Extra inputs are not permitted"),
    ({"query": "pump", "entity_id": "PART-1; DROP"}, "entity_id"),
])
def test_invalid_arguments_are_refused_before_anything_runs(args, message):
    with pytest.raises(ToolArgumentError, match=message):
        search.parse(args)


def test_no_matches_is_a_no_match_evidence_item_not_an_error():
    ledger = EvidenceLedger({"version": "v1", "fingerprint": search(query="pump")["dataset"]["fingerprint"]})
    runner = ToolRunner(ledger, [])
    content, ids = runner.call("search_knowledge", {"query": "zzzz qqqq"}, origin="route")
    assert content["results"] == []
    [ev] = [ledger.get(i) for i in ids]
    assert ev.evidence_type == "no_match" and ev.content["query"] == "zzzz qqqq"


def test_scope_must_be_a_part_or_system():
    ledger = EvidenceLedger({})
    runner = ToolRunner(ledger, [])
    content, ids = runner.call("search_knowledge", {"query": "pump", "entity_id": "FSE-001"}, origin="model")
    assert "must be a Part or ProductSystem" in content["error"] and ids == [] and len(ledger) == 0


def test_scope_entity_missing_is_a_not_found_result():
    result = search(query="pump", entity_id="PART-0999")
    assert result == {"found": False, "class_name": "Part", "entity_id": "PART-0999"}


def test_source_unavailable_is_a_tool_error(monkeypatch):
    from medgraph.api.readiness import NotReady, STATE

    def not_ready():
        raise NotReady(STATE.check())

    monkeypatch.setattr("medgraph.understanding.retrieval.section_index", not_ready)
    runner = ToolRunner(EvidenceLedger({}), [])
    content, ids = runner.call("search_knowledge", {"query": "pump"}, origin="model")
    assert content["error"].startswith("Tool failed: NotReady") and ids == []


def test_dataset_mismatch_is_refused(monkeypatch, index):
    from medgraph.understanding.knowledge import KnowledgeIndex
    from medgraph.understanding.retrieval import SectionIndex

    rows = {"KNOWLEDGE_ARTICLES": [{"article_id": "KA-001", "title": "Other", "body_text": "Symptom: pump noise.",
                                    "published_on": None}]}
    other = SectionIndex(KnowledgeIndex.from_rows(rows, {"version": "v2", "fingerprint": "0" * 64}))
    monkeypatch.setattr("medgraph.understanding.retrieval.section_index", lambda: other)
    runner = ToolRunner(EvidenceLedger({}), [])
    content, ids = runner.call("search_knowledge", {"query": "pump"}, origin="model")
    assert "another dataset" in content["error"] and ids == []


def test_malformed_tool_output_never_becomes_evidence(monkeypatch):
    broken = tools.Tool(search.name, search.description, search.args_model,
                        lambda args: {"results": [{"doc": "KA-001"}]})  # missing class, title, sections
    monkeypatch.setitem(tools.TOOLS, "search_knowledge", broken)
    ledger = EvidenceLedger({})
    runner = ToolRunner(ledger, [])
    content, ids = runner.call("search_knowledge", {"query": "pump"}, origin="model")
    assert ids == [] and len(ledger) == 0
    assert ledger.errors and "unreadable tool result" in ledger.errors[0]["error"]


def test_search_knowledge_reads_no_source_rows():
    from medgraph.api import repository

    counter = {}
    token = repository.QUERY_COUNTER.set(counter)
    try:
        search(query="tube overheating warning", entity_id="SYS-001")
    finally:
        repository.QUERY_COUNTER.reset(token)
    assert counter.get("source_queries", 0) == 0
