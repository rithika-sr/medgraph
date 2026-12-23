"""Mission 05: the common retrieval contract, dense index integrity, fusion and bounded graph enhancement.

No test here needs Ollama: dense retrieval uses a deterministic bag-of-words
embedder, and the committed index artifact is checked offline.
"""

import hashlib
import json
import math

import pytest

from medgraph.retrieval import dense
from medgraph.retrieval.contracts import Query, Scope, in_scope
from medgraph.retrieval.embeddings import (DEFAULT_MODEL, EmbedderIdentity, EmbeddingUnavailable, OllamaEmbedder,
                                           normalize)
from medgraph.retrieval.fusion import FusedRetriever
from medgraph.retrieval.graph import EXPAND_LIMIT, GraphRetriever
from medgraph.retrieval.lexical import LexicalRetriever
from medgraph.understanding.retrieval import section_index, terms
from medgraph.understanding.spec import understand

DIMS = 64


class FakeEmbedder:
    """Hashed bag of words: deterministic, local, and good enough to rank by shared terms."""

    def __init__(self, model="fake:1", digest="d1", dims=DIMS):
        self._identity = EmbedderIdentity("fake", model, digest, dims, "l2", {})
        self.calls = 0

    @property
    def identity(self):
        return self._identity

    def embed(self, texts, task):
        self.calls += 1
        out = []
        for t in texts:
            v = [0.0] * self._identity.dimensions
            for w in terms(t) or ["empty"]:
                v[int(hashlib.sha256(w.encode()).hexdigest(), 16) % self._identity.dimensions] += 1.0
            out.append(normalize(v))
        return out


@pytest.fixture(scope="module")
def index():
    return section_index()


@pytest.fixture(scope="module")
def knowledge(index):
    return index.knowledge


@pytest.fixture(scope="module")
def bm25(index):
    return LexicalRetriever(index)


@pytest.fixture(scope="module")
def fake_dense(index):
    embedder = FakeEmbedder()
    return dense.DenseRetriever(index, embedder, dense.build(index, embedder))


def q(text, knowledge):
    return Query(text, understand(text, knowledge))


# --- common contract and lexical baseline ---------------------------------------------------


def test_lexical_retriever_is_the_mission_05a_ranking_and_is_reproducible(index, bm25):
    run = bm25.retrieve(Query("display keeps flickering"), limit=10)
    expected = [(h.passage.doc, h.passage.section) for h in index.search("display keeps flickering")][:10]
    assert [(r.document_id, r.section) for r in run.results] == expected
    assert run.results == bm25.retrieve(Query("display keeps flickering"), limit=10).results
    assert [r.rank for r in run.results] == list(range(1, len(run.results) + 1))
    assert run.dataset_fingerprint == index.knowledge.fingerprint and run.index_fingerprint == bm25.fingerprint
    assert all(p.kind == "lexical" for r in run.results for p in r.provenance)


def test_documents_are_ranked_by_their_best_section_once_each(bm25):
    run = bm25.retrieve(Query("battery runtime check"), limit=20)
    docs = run.documents()
    assert len(docs) == len(set(docs)) and docs[0] == run.results[0].document_id


def test_version_scope_lists_what_it_excluded(knowledge):
    allowed, excluded = in_scope(knowledge, Scope(include_superseded=False))
    superseded = {d for d, doc in knowledge.documents.items() if not doc.current}
    assert len(superseded) == 7 and not (allowed & superseded)
    assert {e.document_id for e in excluded} == superseded
    assert all(e.reason.startswith("superseded by ") for e in excluded)


def test_no_match_is_an_empty_result_not_an_error(bm25):
    assert bm25.retrieve(Query("zzzz qqqq")).results == []


# --- dense index integrity -------------------------------------------------------------------


def test_dense_ranking_is_deterministic_and_reuses_query_embeddings(fake_dense):
    embedder = fake_dense.embedder
    first = fake_dense.retrieve(Query("ring artifacts in images"), limit=5)
    calls = embedder.calls
    second = fake_dense.retrieve(Query("ring artifacts in images"), limit=5)
    assert first.results == second.results and embedder.calls == calls
    assert all(p.kind == "dense" for r in first.results for p in r.provenance)


def test_dense_refuses_empty_queries(fake_dense):
    with pytest.raises(ValueError):
        fake_dense.retrieve(Query("   "))


def test_dense_index_covers_the_same_passages_as_bm25(index):
    artifact = dense.build(index, FakeEmbedder())
    assert [(e["doc"], e["section"]) for e in artifact["entries"]] == [(p.doc, p.section) for p in index.passages]
    assert artifact["passages_fingerprint"] == json.loads(json.dumps(artifact))["passages_fingerprint"]


@pytest.mark.parametrize("change, message", [
    (lambda a: a.update(dataset_fingerprint="0" * 64), "fingerprint does not match"),
    (lambda a: a["entries"][0]["vector"].pop(), "fingerprint does not match"),
    (lambda a: a["entries"].pop(), "fingerprint does not match"),
])
def test_an_edited_index_is_refused(index, change, message):
    artifact = dense.build(index, FakeEmbedder())
    change(artifact)
    with pytest.raises(dense.IndexIncompatible, match=message):
        dense.validate(artifact, index)


def test_an_index_for_another_dataset_or_other_passages_is_refused(index):
    artifact = dense.build(index, FakeEmbedder())
    artifact["dataset_fingerprint"] = "f" * 64
    artifact["index_fingerprint"] = dense._fingerprint(artifact)  # consistent, but for another dataset
    with pytest.raises(dense.IndexIncompatible, match="another dataset"):
        dense.validate(artifact, index)
    artifact = dense.build(index, FakeEmbedder())
    artifact["entries"][0]["fingerprint"] = "0" * 64
    artifact["index_fingerprint"] = dense._fingerprint(artifact)
    with pytest.raises(dense.IndexIncompatible, match="passages differ"):
        dense.validate(artifact, index)


def test_an_index_from_another_model_or_model_build_is_refused(index):
    artifact = dense.build(index, FakeEmbedder())
    with pytest.raises(dense.IndexIncompatible, match="built with"):
        dense.DenseRetriever(index, FakeEmbedder(model="other:2"), artifact)
    with pytest.raises(dense.IndexIncompatible, match="digest"):
        dense.DenseRetriever(index, FakeEmbedder(digest="d2"), artifact)


def test_a_missing_index_says_how_to_build_it(index, tmp_path):
    with pytest.raises(dense.IndexIncompatible, match="dense build"):
        dense.load(tmp_path / "absent.json", index)


def test_the_committed_index_matches_the_verified_dataset(index):
    """Offline: the saved nomic-embed-text index belongs to dataset v1 and its passages."""
    for unit in ("section", "document"):
        path = dense.artifact_path(DEFAULT_MODEL, unit, index.knowledge.fingerprint)
        artifact = dense.load(path, index)
        assert artifact["embedder"]["model"] == "nomic-embed-text:v1.5"
        assert artifact["embedder"]["dimensions"] == 768
        assert artifact["embedder"]["prefixes"]["document"] == "search_document: "
        assert artifact["embedder"]["prefixes"]["clustering"] == "clustering: "
        first = artifact["entries"][0]["vector"]
        assert math.isclose(math.sqrt(sum(x * x for x in first)), 1.0, abs_tol=1e-5)


def test_embedder_stays_on_the_loopback_interface_and_needs_an_explicit_tag():
    with pytest.raises(ValueError, match="loopback"):
        OllamaEmbedder(base_url="http://example.com:11434")
    with pytest.raises(ValueError, match="explicit tag"):
        OllamaEmbedder(model="nomic-embed-text")


def test_an_unreachable_embedding_server_is_an_explicit_error():
    embedder = OllamaEmbedder(base_url="http://127.0.0.1:9", timeout=0.5)
    with pytest.raises(EmbeddingUnavailable, match="cannot reach"):
        embedder.identity  # noqa: B018


def test_a_zero_vector_is_refused():
    with pytest.raises(EmbeddingUnavailable):
        normalize([0.0, 0.0])


# --- fusion --------------------------------------------------------------------------------


def test_fusion_deduplicates_sections_and_sums_reciprocal_ranks(bm25, fake_dense):
    fused = FusedRetriever(bm25, fake_dense)
    query = Query("ring artifacts reconstructed images")
    run = fused.retrieve(query, limit=40)
    keys = [(r.document_id, r.section) for r in run.results]
    assert len(keys) == len(set(keys))
    a = {(r.document_id, r.section): r.rank for r in bm25.retrieve(query, limit=20).results}
    b = {(r.document_id, r.section): r.rank for r in fake_dense.retrieve(query, limit=20).results}
    top = run.results[0]
    key = (top.document_id, top.section)
    expected = sum(1 / (60 + ranks[key]) for ranks in (a, b) if key in ranks)
    assert math.isclose(top.score, expected, abs_tol=1e-6)
    assert run.results == fused.retrieve(query, limit=40).results


# --- graph enhancement ----------------------------------------------------------------------


def test_entity_promotion_puts_documents_about_the_named_part_first(knowledge, bm25):
    query = q("Why is the gantry bearing on the CX-64 noisy?", knowledge)
    run = GraphRetriever(bm25, entity="promote").retrieve(query)
    about = {d.id for d in knowledge.docs_about("PART-0005")}
    docs = run.documents()
    n = len([d for d in docs if d in about])
    assert set(docs[:n]) <= about
    first = run.results[0]
    assert any(p.kind == "entity_association" and p.path[-1].endswith("PART-0005") for p in first.provenance)


def test_entity_filter_lists_the_documents_it_removed(knowledge, bm25):
    query = q("Why is the gantry bearing on the CX-64 noisy?", knowledge)
    run = GraphRetriever(bm25, entity="filter").retrieve(query)
    about = {d.id for d in knowledge.docs_about("PART-0005")}
    assert set(run.documents()) <= about
    assert {e.document_id for e in run.excluded} == set(knowledge.documents) - about


def test_no_resolved_entity_leaves_the_base_ranking_unchanged(knowledge, bm25):
    query = q("display keeps flickering", knowledge)
    plain = bm25.retrieve(query)
    graph = GraphRetriever(bm25, entity="promote", associate=True).retrieve(query)
    assert [(r.document_id, r.section) for r in graph.results] == [(r.document_id, r.section) for r in plain.results]


def test_version_policy_uses_the_runtime_reading_of_the_question(knowledge, bm25):
    retriever = GraphRetriever(bm25, version=True)
    current = retriever.retrieve(q("gantry bearing grinding noise", knowledge))
    assert all(knowledge.documents[d].current for d in current.documents())
    assert any(e.reason.startswith("superseded") for e in current.excluded)
    for text in ("Which articles replace KA-001?", "gantry bearing interim workaround"):  # replacement, versions
        versions = retriever.retrieve(q(text, knowledge))
        assert not any(e.reason.startswith("superseded") for e in versions.excluded), text


def test_expansion_follows_depends_on_outgoing_one_hop_and_is_bounded(knowledge, bm25):
    # PART-0006 depends on PART-0001, PART-0003 and PART-0004; nothing is followed beyond one hop.
    query = q("What should I check on the PART-0006?", knowledge)
    run = GraphRetriever(bm25, entity="promote", expand=True).retrieve(query, limit=40)
    expanded = [r for r in run.results if any(p.kind == "graph_expansion" for p in r.provenance)]
    assert 0 < len(expanded) <= EXPAND_LIMIT
    for r in expanded:
        path = next(p.path for p in r.provenance if p.kind == "graph_expansion")
        assert path[1].startswith("PART-0006 med:dependsOn ")
        target = path[1].rsplit(" ", 1)[1]
        assert target in knowledge.depends_on["PART-0006"] and target in knowledge.documents[r.document_id].about
    # Incoming direction is never followed: PART-0002 depends on PART-0004, so its documents are not expanded
    # from a question about PART-0004.
    run4 = GraphRetriever(bm25, entity="promote", expand=True).retrieve(q("What should I check on PART-0004?",
                                                                           knowledge), limit=40)
    paths = [p.path for r in run4.results for p in r.provenance if p.kind == "graph_expansion"]
    assert all(p[1].startswith("PART-0004 med:dependsOn ") for p in paths)


def test_a_named_document_comes_with_its_current_revision_first(knowledge, bm25):
    run = GraphRetriever(bm25, version=True, lineage=True).retrieve(q("Is KA-003 still current?", knowledge))
    current = [d.id for d in knowledge.current_of("KA-003")]
    assert current and "KA-003" not in current
    docs = run.documents()
    assert set(docs[: len(current)]) == set(current) and docs[len(current)] == "KA-003"
    assert "KA-003" not in {e.document_id for e in run.excluded}  # named, so eligible though superseded
    path = next(p.path for p in run.results[0].provenance if p.kind == "document_lineage")
    assert path[0] == "KA-003 named in the question"
    assert path[1].endswith("med:supersedes KA-003") and path[-1].startswith(docs[0] + " med:supersedes ")
    others = {d for d in knowledge.documents if not knowledge.documents[d].current} - {"KA-003"}
    assert not others & set(docs)  # other superseded revisions stay excluded


def test_requested_document_class_moves_ahead_within_its_group(knowledge, bm25):
    text = "Newest knowledge article on the PM-8 battery pack?"
    run = GraphRetriever(bm25, entity="promote", version=True, doc_class=True).retrieve(q(text, knowledge))
    assert knowledge.documents[run.results[0].document_id].class_name == "KnowledgeArticle"
    from medgraph.retrieval.graph import requested_class
    assert requested_class("which procedure applies") == "ServiceProcedure"
    assert requested_class("articles or procedures?") is None


def test_associated_documents_are_marked_and_score_zero(knowledge, bm25):
    query = q("detector ring artifacts on the gantry bearing", knowledge)
    base = {r.document_id for r in bm25.retrieve(query, limit=200).results}
    about = {d.id for d in knowledge.docs_about("PART-0005")}
    run = GraphRetriever(bm25, entity="promote", associate=True).retrieve(query, limit=200)
    assert about <= set(run.documents())
    added = [r for r in run.results if r.document_id not in base]
    assert {r.document_id for r in added} == about - base
    assert all(r.score == 0.0 and r.provenance[-1].kind == "entity_association" for r in added)


def test_graph_retrieval_adds_no_fact_to_the_graph(knowledge, bm25):
    from medgraph.api.readiness import STATE

    asserted, inferred, _ = STATE.graph()
    before = (len(asserted), len(inferred))
    GraphRetriever(bm25, entity="promote", associate=True, version=True, expand=True).retrieve(
        q("What should I check on the PART-0006?", knowledge))
    assert (len(asserted), len(inferred)) == before


# --- experiment outputs ----------------------------------------------------------------------


def test_population_is_the_mission_05a_150_questions():
    from medgraph.evaluation import retrieval_experiment as x
    from medgraph.evaluation.dev_eval import load_dev

    assert len(x.population(load_dev())) == 150


def test_a_run_directory_is_never_overwritten(tmp_path, monkeypatch):
    from medgraph.evaluation import retrieval_experiment as x

    monkeypatch.setattr(x, "OUT_DIR", tmp_path)
    monkeypatch.setattr(x, "config", lambda dense: {"commit": "abcdef0123"})
    monkeypatch.setattr(x, "run", lambda dense: {"results": {"runtime": {}}, "per_question": [], "costs": {}})
    monkeypatch.setattr(x, "datetime", type("D", (), {"now": staticmethod(lambda tz=None: FixedNow())}))
    monkeypatch.setattr("sys.argv", ["x", "--no-dense"])
    x.main()
    with pytest.raises(FileExistsError):
        x.main()


class FixedNow:
    def strftime(self, fmt):
        return "20260101T000000Z"

    def isoformat(self, timespec=None):
        return "2026-01-01T00:00:00+00:00"


# --- search_knowledge integration (ADR 0009) -------------------------------------------------


def test_search_knowledge_brings_a_named_documents_current_revision_first(knowledge):
    from medgraph.agent import tools

    result = tools.TOOLS["search_knowledge"](query="Is KA-003 still current?")
    current = {d.id for d in knowledge.current_of("KA-003")}
    first = result["results"][0]
    assert first["doc"] in current and first["version"]["current"]
    assert first["graph"][0]["kind"] == "document_lineage" and first["graph"][0]["path"][0].startswith("KA-003")
    named = next(r for r in result["results"] if r["doc"] == "KA-003")
    assert named["version"]["current"] is False  # named, so returned, and labelled as superseded
    assert "ranking" in result and "not evidence" in result["note"]


def test_a_document_reached_only_through_the_graph_carries_exact_text_and_no_score(knowledge):
    from medgraph.agent import tools

    result = tools.TOOLS["search_knowledge"](query="Is KA-003 still current?", limit=10)
    graph_only = [r for r in result["results"] if r["score"] == 0.0]
    assert graph_only
    for r in graph_only:
        section = r["sections"][0]
        assert section["matched_terms"] == [] and section["score"] == 0.0
        assert knowledge.documents[r["doc"]].section(section["section"]) == section["text"]


def test_graph_reasons_never_become_ledger_facts():
    from medgraph.agent import tools
    from medgraph.verification.ledger import EvidenceLedger

    args = {"query": "Is KA-003 still current?"}
    result = tools.TOOLS["search_knowledge"](**args)
    ledger = EvidenceLedger({"version": "v1", "fingerprint": result["dataset"]["fingerprint"]})
    items = ledger.register("call-1", "search_knowledge", args, result)
    facts = [e for e in items if e.evidence_type == "fact"]
    assert facts and all(e.content["p"] in ("med:documents", "med:appliesTo") for e in facts)
