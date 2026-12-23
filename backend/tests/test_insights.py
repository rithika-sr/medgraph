"""Question intelligence page data: demand only, no answer keys, reproducible, labels kept apart."""
from __future__ import annotations

import json

import pytest

from medgraph import insights


@pytest.fixture(scope="module")
def data():
    return insights.build()


def test_only_demand_annotation_lines_are_parsed(tmp_path, monkeypatch):
    (tmp_path / "splits.jsonl").write_text("\n".join(json.dumps(r) for r in [
        {"question_id": "QC-1", "split": "demand"}, {"question_id": "QC-2", "split": "heldout"},
        {"question_id": "QC-3", "split": "challenge"}, {"question_id": "QC-4", "split": "dev"}]) + "\n")
    (tmp_path / "questions.jsonl").write_text("\n".join(json.dumps({"question_id": q, "text": q}) for q in
                                                        ("QC-1", "QC-2", "QC-3", "QC-4")) + "\n")
    # Every line except the demand one is invalid JSON: parsing any of them would raise.
    (tmp_path / "annotations.jsonl").write_text(
        json.dumps({"question_id": "QC-1", "answerability": "answerable"}) + "\n"
        + '{"question_id": "QC-2", BROKEN\n{"question_id": "QC-3", BROKEN\n{"question_id": "QC-4", BROKEN\n')
    monkeypatch.setattr(insights, "CORPUS", tmp_path)
    questions, annotations, sizes = insights.load_demand()
    assert [q["question_id"] for q in questions] == ["QC-1"] and list(annotations) == ["QC-1"]
    assert sizes == {"demand": 1, "heldout": 1, "challenge": 1, "dev": 1}


def test_page_data_holds_no_evaluation_questions_or_answer_keys(data):
    text = insights.render(data)
    splits = [json.loads(line) for line in (insights.CORPUS / "splits.jsonl").read_text().splitlines()]
    protected = {s["question_id"] for s in splits if s["split"] != "demand"}
    demand_texts = {q["text"] for q in insights.load_demand()[0]}
    protected_texts = {json.loads(line)["text"] for line in (insights.CORPUS / "questions.jsonl").read_text().splitlines()
                       if json.loads(line)["question_id"] in protected} - demand_texts
    assert not any(qid in text for qid in protected)
    shown = {w["text"] for n in data["needs"] for w in n["wordings"]}
    shown |= {t for c in (data["clusters"] or {}).get("clusters", []) for t in c["examples"] + [c["medoid"]]}
    assert shown <= demand_texts and not shown & protected_texts
    for key in ("reference_answer", "expected_structured_claims", "required_evidence", "hard_negatives",
                "acceptable_evidence"):
        assert key not in text


def test_counts_match_the_demand_partition(data):
    questions, _, sizes = insights.load_demand()
    assert data["demand"]["records"] == len(questions) == sizes["demand"]
    assert sum(n["records"] for n in data["needs"]) == len(questions)
    assert sum(i["records"] for i in data["intents"]) == len(questions)
    assert sum(c["records"] for c in data["coverage"]) == len(questions)
    assert data["corpus"]["questions"] == sum(sizes.values())


def test_documents_come_from_the_graph_for_the_needs_components(data):
    from medgraph.understanding.knowledge import knowledge_index

    k = knowledge_index()
    for need in data["needs"]:
        expected = {d.id for c in need["components"] for d in k.docs_about(c["id"])}
        assert {d["id"] for d in need["documents"]} == expected


def test_committed_page_data_is_current(data):
    assert insights.OUT.read_text(encoding="utf-8") == insights.render(data)
    assert insights.EVAL_OUT.read_text(encoding="utf-8") == insights.render(insights.build_evaluation())


def test_evaluation_shows_measured_dev_results_only():
    ev = insights.build_evaluation()
    assert ev["retrieval"]["split"] == "dev" and ev["retrieval"]["questions"] == 150
    assert [m["name"] for m in ev["retrieval"]["methods"]][:3] == ["BM25", "Dense", "Hybrid"]
    assert sum(m["served"] for m in ev["retrieval"]["methods"]) == 1


def test_clusters_are_stored_with_model_identity_and_never_use_labels(data):
    stored = json.loads(insights.CLUSTERS.read_text(encoding="utf-8"))
    assert stored["embedder"]["model"] == "nomic-embed-text:v1.5" and stored["embedder"]["digest"]
    assert stored["method"]["inputs"].startswith("distinct demand question texts only")
    texts = sorted({q["text"] for q in insights.load_demand()[0]})
    assert sorted(t for c in stored["clusters"] for t in c["texts"]) == texts
    assert data["clusters"]["count"] == len(stored["clusters"])


def test_agglomeration_is_deterministic_and_respects_the_threshold():
    a, b, c = [1.0, 0.0], [0.96, 0.28], [0.0, 1.0]
    assert insights.agglomerate([a, b, c], 0.9) == [0, 0, 1]
    assert insights.agglomerate([a, b, c], 0.99) == [0, 1, 2]
    assert insights.agglomerate([c, a, b], 0.9) == [0, 1, 1]
