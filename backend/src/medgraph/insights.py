"""Question intelligence for the web app: what the synthetic demand log asks, and what the dataset covers.

    uv run python -m medgraph.insights                 # write ../web/public/snapshot/insights.json and evaluation.json
    uv run python -m medgraph.insights --check         # fail if the committed file is stale
    uv run python -m medgraph.insights cluster         # embed demand texts (local Ollama) and cluster them

Only the ``demand`` partition is read. Split rows are read first, and an
annotation line is parsed only when its question ID belongs to demand, so
held-out and challenge answer keys are never loaded here. Evaluation
partitions contribute their sizes and nothing else.

Two kinds of grouping are reported and kept apart:

- **Reference intents** (``intents-v1``) are predefined categories assigned by
  rule when the corpus was generated. They are not discovered.
- **Discovered clusters** come from embeddings of the distinct demand texts
  (``nomic-embed-text:v1.5``, ``clustering:`` prefix) and average-linkage
  agglomerative clustering on cosine similarity. Intent labels are not an
  input; they are compared with the clusters afterwards. The clusters are
  computed once with ``cluster`` and stored in ``data/indexes/clusters/``,
  so building the page needs no model.

Coverage is the reference answerability label of each information need
(assigned by rule from the dataset, not human-reviewed), shown next to the
documents the graph links to the need's components. A retrieval score is
never used as evidence of coverage. Reference answers are not published.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
CORPUS = REPO / "data" / "questions" / "v1"
OUT = REPO / "web" / "public" / "snapshot" / "insights.json"
EVAL_OUT = REPO / "web" / "public" / "snapshot" / "evaluation.json"
RETRIEVAL_RUN = REPO / "docs" / "evaluation" / "retrieval" / "runs" / "20261223T205758Z-8ac39d9"
END_TO_END_RUN = REPO / "docs" / "evaluation" / "end_to_end" / "runs" / "20261223T211127Z-8e57f0c"
SERVED = "bm25+version+entity_promote+lineage+doc_class"
SHOWN_METHODS = [("bm25", "BM25", "lexical"), ("dense", "Dense", "embeddings"), ("hybrid", "Hybrid", "rank fusion"),
                 (SERVED, "BM25 + graph", "served"),
                 ("dense+version+entity_promote+lineage+doc_class", "Dense + graph", "embeddings"),
                 ("hybrid+version+entity_promote+lineage+doc_class", "Hybrid + graph", "rank fusion")]
CLUSTERS = REPO / "data" / "indexes" / "clusters" / "demand_nomic-embed-text-v1.5.json"
CLUSTER_FORMAT = "medgraph-demand-clusters/1"
LINKAGE = "average"
MIN_SIMILARITY = 0.80  # merge while the average cosine similarity between two clusters is at least this

COVERAGE = {
    "answerable": ("documented", "Documented", "The dataset holds the answer: a current article, procedure or record."),
    "partially_answerable": ("partial", "Partly documented",
                             "Some of the answer is documented, for example checks without a fix."),
    "superseded_only": ("superseded", "Superseded only",
                        "Only an older revision addressed it; the current revision does not."),
    "unanswerable_knowledge_gap": ("gap", "Documentation gap",
                                   "The equipment exists, but no document in the dataset gives the answer."),
    "unanswerable_missing_entity": ("not_in_dataset", "Not in the dataset",
                                    "The question names equipment or a record the dataset does not have."),
    "ambiguous": ("ambiguous", "Needs clarification", "The wording fits more than one device or part."),
    "out_of_scope": ("out_of_scope", "Out of scope", "Outside equipment field service, for example clinical advice."),
}
COVERAGE_ORDER = ["documented", "partial", "superseded", "gap", "not_in_dataset", "ambiguous", "out_of_scope"]
_QID = re.compile(r'"question_id":\s*"([^"]+)"')
_ID = re.compile(r"\b(?:INC|WO|KA|PROC|SYS|PART|FSE|SITE|DEPT)-\d{3,4}\b")


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_demand() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], Counter]:
    """Demand questions (with their split row) and their annotations; split sizes for the rest."""
    splits = _jsonl(CORPUS / "splits.jsonl")
    sizes = Counter(s["split"] for s in splits)
    demand_ids = {s["question_id"] for s in splits if s["split"] == "demand"}
    questions = [q for q in _jsonl(CORPUS / "questions.jsonl") if q["question_id"] in demand_ids]
    annotations: dict[str, dict[str, Any]] = {}
    for line in (CORPUS / "annotations.jsonl").read_text(encoding="utf-8").splitlines():
        m = _QID.search(line)
        if m and m.group(1) in demand_ids:  # parse demand rows only
            row = json.loads(line)
            annotations[row["question_id"]] = row
    return questions, annotations, sizes


def texts_fingerprint(texts: list[str]) -> str:
    return hashlib.sha256("\n".join(texts).encode("utf-8")).hexdigest()


# --- clustering (needs the local embedding model; run once, result committed) ---------------


def agglomerate(vectors: list[list[float]], min_similarity: float = MIN_SIMILARITY) -> list[int]:
    """Average-linkage agglomerative clustering on cosine similarity (vectors are L2-normalised).

    Deterministic: ties merge the pair with the smallest indices. Returns a cluster number per vector,
    numbered by each cluster's smallest member index.
    """
    from medgraph.retrieval.embeddings import dot

    n = len(vectors)
    sim = [[dot(vectors[i], vectors[j]) for j in range(n)] for i in range(n)]
    members: dict[int, list[int]] = {i: [i] for i in range(n)}
    # Sum of pairwise similarities between clusters, so the average is total / (|a| * |b|).
    total: dict[tuple[int, int], float] = {(i, j): sim[i][j] for i in range(n) for j in range(i + 1, n)}
    while len(members) > 1:
        best, pair = None, None
        for (a, b), s in total.items():
            avg = s / (len(members[a]) * len(members[b]))
            if best is None or avg > best:
                best, pair = avg, (a, b)
        if best is None or best < min_similarity or pair is None:
            break
        a, b = pair
        for c in members:
            if c in (a, b):
                continue
            ka, kb = (min(a, c), max(a, c)), (min(b, c), max(b, c))
            total[ka] = total.get(ka, 0.0) + total.pop(kb)
        del total[(a, b)]
        members[a].extend(members.pop(b))
    labels = [0] * n
    for number, (_, idx) in enumerate(sorted((min(m), m) for m in members.values())):
        for i in idx:
            labels[i] = number
    return labels


def build_clusters() -> dict[str, Any]:
    from medgraph.retrieval.embeddings import OllamaEmbedder, dot

    questions, _, _ = load_demand()
    texts = sorted({q["text"] for q in questions})
    embedder = OllamaEmbedder()
    vectors = embedder.embed(texts, "clustering")
    labels = agglomerate(vectors)
    groups: dict[int, list[int]] = defaultdict(list)
    for i, label in enumerate(labels):
        groups[label].append(i)
    clusters = []
    for label, idx in sorted(groups.items()):
        # Medoid: the member with the highest average similarity to the others.
        medoid = max(idx, key=lambda i: (sum(dot(vectors[i], vectors[j]) for j in idx), -i))
        clusters.append({"cluster": label, "texts": [texts[i] for i in idx], "medoid": texts[medoid]})
    return {
        "format": CLUSTER_FORMAT,
        "embedder": embedder.identity.as_dict(),
        "task_prefix": "clustering",
        "method": {"algorithm": "agglomerative", "linkage": LINKAGE, "similarity": "cosine",
                   "min_average_similarity": MIN_SIMILARITY, "deterministic": True,
                   "inputs": "distinct demand question texts only; no labels"},
        "texts": len(texts),
        "texts_fingerprint": texts_fingerprint(texts),
        "clusters": clusters,
    }


# --- the page data -----------------------------------------------------------------------------


def _adjusted_rand(a: list[str], b: list[Any]) -> float:
    """Adjusted Rand index between two labelings of the same items."""
    def c2(x: int) -> float:
        return x * (x - 1) / 2

    n = len(a)
    pairs = Counter(zip(a, b))
    sum_ij = sum(c2(v) for v in pairs.values())
    sum_a = sum(c2(v) for v in Counter(a).values())
    sum_b = sum(c2(v) for v in Counter(b).values())
    expected = sum_a * sum_b / c2(n)
    top = (sum_a + sum_b) / 2
    return round((sum_ij - expected) / (top - expected), 3) if top != expected else 1.0


def build() -> dict[str, Any]:
    from medgraph.understanding.knowledge import knowledge_index

    questions, ann, sizes = load_demand()
    taxonomy = json.loads((CORPUS / "taxonomy.json").read_text(encoding="utf-8"))
    intent_name = {i["intent_id"]: i["name"] for i in taxonomy["intents"]}
    k = knowledge_index()

    def entity(eid: str) -> dict[str, Any]:
        return {"id": eid, "label": k.labels.get(eid, eid), "class": k.classes.get(eid)}

    by_need: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for q in questions:
        by_need[q["paraphrase_group_id"]].append(q)

    needs = []
    for need_id, rows in by_need.items():
        a = ann[rows[0]["question_id"]]
        key, label, _ = COVERAGE[a["answerability"]]
        wordings = Counter(r["text"] for r in rows)
        # Most asked wording first; ties by text so the output is stable.
        ranked = sorted(wordings.items(), key=lambda kv: (-kv[1], kv[0]))
        docs, seen = [], set()
        for part in a["component_ids"]:
            for d in k.docs_about(part):
                if d.id in seen:
                    continue
                seen.add(d.id)
                newer = [n.id for n in k.current_of(d.id) if n.id != d.id]
                docs.append({"id": d.id, "label": d.title, "class": d.class_name,
                             "current": d.current, "superseded_by": newer, "about": part})
        docs.sort(key=lambda d: (not d["current"], d["class"], d["id"]))
        times = sorted(r["asked_at"] for r in rows if r["asked_at"])
        named = sorted({m.group(0) for t in wordings for m in _ID.finditer(t)
                        if m.group(0) in k.labels and m.group(0) not in a["system_ids"] + a["component_ids"]})
        needs.append({
            "need_id": need_id,
            "records": len(rows),
            "sessions": len({r["session_id"] for r in rows}),
            "intent_id": a["intent_id"],
            "intent": intent_name.get(a["intent_id"], a["intent_id"]),
            "coverage": key,
            "coverage_label": label,
            "question": ranked[0][0],
            "wordings": [{"text": t, "records": n} for t, n in ranked],
            "systems": [entity(s) for s in a["system_ids"]],
            "components": [{**entity(p), "system": k.system_of_part.get(p)} for p in a["component_ids"]],
            "documents": docs,
            "records_named": [entity(e) for e in named],
            "first_asked": times[0] if times else None,
            "last_asked": times[-1] if times else None,
        })
    needs.sort(key=lambda n: (-n["records"], n["need_id"]))
    # The corpus group ids name the reference label (PG-MISSING-...), and the
    # static snapshot carries no corpus ids at all: publish an opaque rank key.
    for rank, n in enumerate(needs, 1):
        n["need_id"] = f"need-{rank:03d}"

    intents = Counter(ann[q["question_id"]]["intent_id"] for q in questions)
    intent_needs = Counter(n["intent_id"] for n in needs)
    coverage_records = Counter(n["coverage"] for n in needs for _ in range(n["records"]))
    coverage_needs = Counter(n["coverage"] for n in needs)
    months = Counter(q["asked_at"][:7] for q in questions if q["asked_at"])
    times = sorted(q["asked_at"] for q in questions if q["asked_at"])

    data: dict[str, Any] = {
        "source": "medgraph.insights: demand partition of qc-v1 and dataset v1; reference labels by rule",
        "corpus": {"version": "qc-v1", "questions": sum(sizes.values()),
                   "partitions": {s: sizes[s] for s in ("demand", "dev", "heldout", "challenge")}},
        "dataset": {"version": k.identity.get("version"), "fingerprint": k.identity.get("fingerprint")},
        "demand": {"records": len(questions), "sessions": len({q["session_id"] for q in questions}),
                   "needs": len(needs), "distinct_texts": len({q["text"] for q in questions}),
                   "from": times[0][:10], "to": times[-1][:10],
                   "by_month": [{"month": m, "records": months[m]} for m in sorted(months)],
                   "top10_share": round(sum(n["records"] for n in needs[:10]) / len(questions), 3)},
        "intents": [{"intent_id": i, "name": intent_name.get(i, i), "records": intents[i], "needs": intent_needs[i]}
                    for i, _ in sorted(intents.items(), key=lambda kv: (-kv[1], kv[0]))],
        "coverage_definitions": [{"key": key, "label": label, "meaning": meaning}
                                 for key, label, meaning in sorted(COVERAGE.values(),
                                                                   key=lambda v: COVERAGE_ORDER.index(v[0]))],
        "coverage": [{"key": key, "records": coverage_records[key], "needs": coverage_needs[key]}
                     for key in COVERAGE_ORDER if coverage_needs[key]],
        "needs": needs,
        "clusters": None,
    }
    data["clusters"] = _clusters_for_page(questions, ann, intent_name)
    return data


def _clusters_for_page(questions: list[dict[str, Any]], ann: dict[str, dict[str, Any]],
                       intent_name: dict[str, str]) -> dict[str, Any] | None:
    if not CLUSTERS.exists():
        return None
    stored = json.loads(CLUSTERS.read_text(encoding="utf-8"))
    texts = sorted({q["text"] for q in questions})
    if stored.get("format") != CLUSTER_FORMAT or stored.get("texts_fingerprint") != texts_fingerprint(texts):
        raise RuntimeError(f"{CLUSTERS} was built from other demand texts: rerun `python -m medgraph.insights cluster`")
    records_of = Counter(q["text"] for q in questions)
    intent_of_text = {q["text"]: ann[q["question_id"]]["intent_id"] for q in questions}
    clusters = []
    for c in stored["clusters"]:
        records = sum(records_of[t] for t in c["texts"])
        intents = Counter()
        for t in c["texts"]:
            intents[intent_of_text[t]] += records_of[t]
        top, top_n = intents.most_common(1)[0]
        examples = sorted(c["texts"], key=lambda t: (-records_of[t], t))
        clusters.append({"cluster": c["cluster"], "texts": len(c["texts"]), "records": records,
                         "medoid": c["medoid"], "examples": examples[:4],
                         "reference_intent": {"intent_id": top, "name": intent_name.get(top, top),
                                              "share": round(top_n / records, 3)}})
    clusters.sort(key=lambda c: (-c["records"], c["cluster"]))
    # Agreement with the reference intents, computed after clustering (text level).
    label_of = {t: c["cluster"] for c in stored["clusters"] for t in c["texts"]}
    ari = _adjusted_rand([intent_of_text[t] for t in texts], [label_of[t] for t in texts])
    return {
        "embedder": stored["embedder"], "method": stored["method"], "texts": stored["texts"],
        "count": len(clusters), "singletons": sum(c["texts"] == 1 for c in clusters),
        "adjusted_rand_vs_reference_intents": ari,
        "clusters": clusters,
    }


def build_evaluation() -> dict[str, Any]:
    """Measured results for the How it works page, read from the recorded Mission 05 runs."""
    results = json.loads((RETRIEVAL_RUN / "results.json").read_text(encoding="utf-8"))
    analysis = json.loads((RETRIEVAL_RUN / "analysis.json").read_text(encoding="utf-8"))
    config = json.loads((RETRIEVAL_RUN / "config.json").read_text(encoding="utf-8"))
    runtime = results["results"]["runtime"]
    rows = []
    for key, name, kind in SHOWN_METHODS:
        m = runtime[key]
        rows.append({"method": key, "name": name, "kind": kind, "served": key == SERVED,
                     "hit_at_1": m["hit@1"]["rate"], "hit_at_5": m["hit@5"]["rate"], "mrr": m["mrr"],
                     "ndcg_at_5": m["ndcg@5"], "older_revision_above": m["older_revision_above"]["n"]})
    final = analysis["paired"][f"dense+version+entity_promote+lineage+doc_class vs {SERVED} [all]"]
    e2e = {}
    for name in ("live_dev_run_offline_run1", "live_regression_run_offline_run1",
                 "live_dev_run_offline_model_only_run1", "live_dev_run_offline_model_only_run2"):
        s = json.loads((END_TO_END_RUN / f"{name}.json").read_text(encoding="utf-8"))["summary"]
        e2e[name] = {"questions": s["questions"], "expected_behaviour": s["behavior_match"],
                     "routed": s["deterministic"], "model_calls": s["model_calls"],
                     "unsupported_in_answer": s["unsupported_in_answer"], "errors": s["errors"]}
    return {
        "source": "medgraph.insights: recorded Mission 05 runs",
        "retrieval": {
            "run": RETRIEVAL_RUN.name, "population": config["population"], "questions": runtime["bm25"]["questions"],
            "split": "dev", "protocol": "runtime (no annotations at query time)", "methods": rows,
            "final_dense_vs_served": {"mrr_delta": final["mrr_delta"], "ci95": final["mrr_delta_95ci"]},
        },
        "end_to_end": {"run": END_TO_END_RUN.name, **e2e},
    }


def render(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ["cluster"]:
        result = build_clusters()
        CLUSTERS.parent.mkdir(parents=True, exist_ok=True)
        CLUSTERS.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{CLUSTERS.relative_to(REPO)}: {len(result['clusters'])} clusters from {result['texts']} texts")
        return
    outputs = {OUT: render(build()), EVAL_OUT: render(build_evaluation())}
    if "--check" in args:
        stale = [p for p, text in outputs.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
        for p in stale:
            print(f"{p.relative_to(REPO)} is stale: run `uv run python -m medgraph.insights`")
        if stale:
            raise SystemExit(1)
        print("insights and evaluation data are up to date")
        return
    for path, text in outputs.items():
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path.relative_to(REPO)}")


if __name__ == "__main__":
    main()
