"""Mission 05 comparative retrieval experiment (dev split only).

Every method ranks the same passages for the same 150 dev questions (the
Mission 05A population) and is scored against the same dev relevance grades.
Annotations are read only to score; no retriever sees them.

Two protocols:

- ``m05a``: the Mission 05A protocol, kept for the before-and-after
  comparison. Superseded revisions are excluded unless the *annotated* intent
  is INT-06 or INT-08. That uses evaluation metadata to set a retrieval
  filter, so it overstates what a runtime system can do;
- ``runtime``: no annotation reaches retrieval. Every method sees current and
  superseded revisions; a graph method's version mechanism decides from the
  runtime QuestionSpec. This is the primary protocol.

Each run records its configuration before it starts, writes to a new
directory ``docs/evaluation/retrieval/runs/<run id>/`` and refuses to
overwrite one.

    uv run python -m medgraph.evaluation.retrieval_experiment            # needs the local embedding model
    uv run python -m medgraph.evaluation.retrieval_experiment --no-dense # lexical and graph methods only
    uv run python -m medgraph.evaluation.retrieval_experiment --analyze <run id>  # subsets, extra pairs

``--analyze`` reads a run's saved per-question output and writes
``analysis.json`` beside it: results on the questions that name a document,
on those that ask for a document class, on the rest (which no mechanism tuned
on dev failures touches), extra paired comparisons, and the remaining top-1
failures. It re-ranks nothing.
"""

from __future__ import annotations

import json
import math
import random
import statistics
import subprocess
import sys
import time
import tracemalloc
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from medgraph.evaluation.dev_eval import QUESTIONS_DIR, REPO, load_dev

OUT_DIR = REPO / "docs" / "evaluation" / "retrieval" / "runs"
DOC_INTENTS = ("INT-01", "INT-02", "INT-03", "INT-06", "INT-08")
ELIGIBLE = ("answerable", "partially_answerable", "superseded_only")
KS = (1, 3, 5)
SEED = 7
BOOTSTRAP = 2000

METRICS = {
    "hit@k": "share of questions with at least one relevant document (grade >= 2) in the top k "
             "(Mission 05A called this recall@k)",
    "recall@5": "relevant documents found in the top 5, summed over questions, over all relevant documents",
    "precision@k": "mean over questions of (relevant documents in the top k) / k",
    "mrr": "mean of 1 / rank of the first relevant document (0 when none is ranked)",
    "ndcg@5": "graded: gain 2^grade - 1 with the best grade per document (2 or 3); ideal from the annotated grades",
    "complete@5": "share of questions whose every required evidence set has a document in the top 5",
    "section_hit@k": "for questions graded at section level: the exact relevant section in the top k sections",
    "hard_negative_above": "an annotated hard-negative document ranked above the first relevant one",
    "older_revision_above": "a superseded revision of a relevant current document ranked above the first relevant",
    "superseded_top1": "the top document is superseded although the question is not about versions (runtime only)",
}


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=False).stdout.strip()


def _ratio(n: int, d: int) -> dict[str, Any]:
    return {"n": n, "of": d, "rate": round(n / d, 3) if d else None}


def _doc(ref: str) -> str:
    return ref.split(":", 1)[1].split("#")[0]


def population(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        if r["intent_id"] not in DOC_INTENTS or r["answerability"] not in ELIGIBLE:
            continue
        if any(k.startswith("doc:") and g >= 2 for k, g in r["relevance"].items()):
            out.append(r)
    return out


def gold(r: dict[str, Any]) -> dict[str, Any]:
    grades: dict[str, int] = {}
    sections: set[tuple[str, str]] = set()
    for ref, g in r["relevance"].items():
        if not ref.startswith("doc:") or g < 2:
            continue
        d = _doc(ref)
        grades[d] = max(grades.get(d, 0), g)
        if "#" in ref:
            sections.add((d, ref.split("#", 1)[1]))
    required = [{_doc(x) for x in group if x.startswith("doc:")} for group in r["required_evidence"]]
    required = [g for g in required if g]
    negatives = {_doc(h["ref"]) for h in r.get("hard_negatives", []) if h["ref"].startswith("doc:")}
    return {"grades": grades, "sections": sections, "required": required, "negatives": negatives}


def score_question(ranked_docs: list[str], ranked_sections: list[tuple[str, str]], g: dict[str, Any],
                   knowledge: Any, versions_question: bool) -> dict[str, Any]:
    rel = g["grades"]
    first = next((i for i, d in enumerate(ranked_docs) if d in rel), None)
    out: dict[str, Any] = {f"hit@{k}": first is not None and first < k for k in KS}
    out["rr"] = 0.0 if first is None else 1 / (first + 1)
    out["first"] = None if first is None else first + 1
    top5 = ranked_docs[:5]
    out["relevant_in_5"] = sum(d in rel for d in top5)
    out["relevant_total"] = len(rel)
    for k in KS:
        out[f"p@{k}"] = sum(d in rel for d in ranked_docs[:k]) / k
    dcg = sum((2 ** rel[d] - 1) / math.log2(i + 2) for i, d in enumerate(top5) if d in rel)
    ideal = sorted(rel.values(), reverse=True)[:5]
    idcg = sum((2 ** v - 1) / math.log2(i + 2) for i, v in enumerate(ideal))
    out["ndcg@5"] = dcg / idcg if idcg else 0.0
    out["complete@5"] = bool(g["required"]) and all(group & set(top5) for group in g["required"])
    cut = ranked_docs[: first if first is not None else len(ranked_docs)]
    out["hard_negative_above"] = bool(g["negatives"] & set(cut))
    current = {d for d in rel if d in knowledge.documents and knowledge.documents[d].current}
    older = {x.id for d in current for x in knowledge.lineage(d) if not x.current}
    out["older_revision_above"] = bool(current and older & set(cut))
    out["superseded_top1"] = bool(ranked_docs) and not versions_question and \
        not knowledge.documents[ranked_docs[0]].current
    if g["sections"]:
        sfirst = next((i for i, s in enumerate(ranked_sections) if s in g["sections"]), None)
        out["section"] = {f"hit@{k}": sfirst is not None and sfirst < k for k in KS}
    return out


def aggregate(scores: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(scores)
    out: dict[str, Any] = {"questions": n}
    for k in KS:
        out[f"hit@{k}"] = _ratio(sum(s[f"hit@{k}"] for s in scores), n)
    out["recall@5"] = _ratio(sum(s["relevant_in_5"] for s in scores), sum(s["relevant_total"] for s in scores))
    for k in KS:
        out[f"precision@{k}"] = round(statistics.mean(s[f"p@{k}"] for s in scores), 3) if n else None
    out["mrr"] = round(statistics.mean(s["rr"] for s in scores), 3) if n else None
    out["ndcg@5"] = round(statistics.mean(s["ndcg@5"] for s in scores), 3) if n else None
    out["complete@5"] = _ratio(sum(s["complete@5"] for s in scores), n)
    sec = [s["section"] for s in scores if "section" in s]
    out["section_level"] = {"questions": len(sec), **{f"hit@{k}": _ratio(sum(x[f"hit@{k}"] for x in sec), len(sec))
                                                       for k in KS}}
    for key in ("hard_negative_above", "older_revision_above", "superseded_top1"):
        out[key] = _ratio(sum(s[key] for s in scores), n)
    return out


def paired(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> dict[str, Any]:
    """b against a on the same questions: hit@1 wins and losses, exact sign test, bootstrap CI of MRR delta."""
    wins = sum(y["hit@1"] and not x["hit@1"] for x, y in zip(a, b))
    losses = sum(x["hit@1"] and not y["hit@1"] for x, y in zip(a, b))
    m = wins + losses
    tail = sum(math.comb(m, i) for i in range(0, min(wins, losses) + 1)) / 2 ** m if m else 1.0
    deltas = [y["rr"] - x["rr"] for x, y in zip(a, b)]
    rng = random.Random(SEED)
    boot = sorted(statistics.mean(rng.choices(deltas, k=len(deltas))) for _ in range(BOOTSTRAP))
    return {"hit@1_wins": wins, "hit@1_losses": losses, "sign_test_p": float(f"{min(1.0, 2 * tail):.2g}"),
            "mrr_delta": round(statistics.mean(deltas), 3),
            "mrr_delta_95ci": [round(boot[int(0.025 * BOOTSTRAP)], 3), round(boot[int(0.975 * BOOTSTRAP) - 1], 3)],
            "rr_better": sum(d > 1e-9 for d in deltas), "rr_worse": sum(d < -1e-9 for d in deltas)}


def auroc(positives: list[float], negatives: list[float]) -> float | None:
    """Probability that an answerable question's top score exceeds a knowledge-gap question's (ties count 1/2)."""
    if not positives or not negatives:
        return None
    total = sum(1.0 if p > q else 0.5 if p == q else 0.0 for p in positives for q in negatives)
    return round(total / (len(positives) * len(negatives)), 3)


def build_methods(dense: bool) -> tuple[dict[str, Any], dict[str, Any]]:
    from medgraph.retrieval.fusion import FusedRetriever
    from medgraph.retrieval.graph import GraphRetriever
    from medgraph.retrieval.lexical import LexicalRetriever
    from medgraph.understanding.retrieval import section_index

    costs: dict[str, Any] = {}
    index = section_index()
    t = time.perf_counter()
    from medgraph.understanding.retrieval import SectionIndex
    SectionIndex(index.knowledge)
    costs["bm25_build_ms"] = round((time.perf_counter() - t) * 1000, 2)
    costs["bm25_postings"] = sum(len(set(p.terms)) for p in index.passages)
    bm25 = LexicalRetriever(index)
    methods: dict[str, Any] = {}

    def ladder(prefix: str, base: Any, expand: bool) -> None:
        """The base, then one graph mechanism added at a time (the ablation)."""
        g = GraphRetriever
        methods[prefix] = base
        methods[f"{prefix}+version"] = g(base, version=True)
        methods[f"{prefix}+entity_filter"] = g(base, entity="filter")
        methods[f"{prefix}+entity_promote"] = g(base, entity="promote")
        methods[f"{prefix}+version+entity_promote"] = g(base, entity="promote", version=True)
        methods[f"{prefix}+version+entity_promote+associate"] = g(base, entity="promote", associate=True,
                                                                   version=True)
        methods[f"{prefix}+version+entity_promote+lineage"] = g(base, entity="promote", version=True, lineage=True)
        methods[f"{prefix}+version+entity_promote+lineage+doc_class"] = g(base, entity="promote", version=True,
                                                                           lineage=True, doc_class=True)
        methods[f"{prefix}+version+lineage+doc_class"] = g(base, version=True, lineage=True, doc_class=True)
        if expand:
            methods[f"{prefix}+version+entity_promote+associate+expand"] = g(base, entity="promote", associate=True,
                                                                              version=True, expand=True)

    ladder("bm25", bm25, expand=True)
    if dense:
        from medgraph.retrieval import dense as dense_mod
        from medgraph.retrieval.embeddings import OllamaEmbedder

        embedder = OllamaEmbedder()
        identity = embedder.identity
        t = time.perf_counter()
        rebuilt = dense_mod.build(index, embedder, "section")
        costs["dense_section_build_s"] = round(time.perf_counter() - t, 2)
        tracemalloc.start()
        dsec = dense_mod.load_retriever(index, embedder, "section")
        costs["dense_section_memory_mb"] = round(tracemalloc.get_traced_memory()[1] / 1e6, 1)
        tracemalloc.stop()
        costs["dense_section_rebuild_identical"] = rebuilt["index_fingerprint"] == dsec.fingerprint
        path = dense_mod.artifact_path(identity.model, "section", index.knowledge.fingerprint or "")
        costs["dense_section_artifact_bytes"] = path.stat().st_size
        ddoc = dense_mod.load_retriever(index, embedder, "document")
        costs["dense_document_artifact_bytes"] = dense_mod.artifact_path(
            identity.model, "document", index.knowledge.fingerprint or "").stat().st_size
        hybrid = FusedRetriever(bm25, dsec)
        ladder("dense", dsec, expand=False)
        methods["dense_document"] = ddoc
        methods["dense_document+version"] = GraphRetriever(ddoc, version=True)
        ladder("hybrid", hybrid, expand=True)
        costs["embedder"] = identity.as_dict()
    return methods, costs


def run(dense: bool) -> dict[str, Any]:
    from medgraph.agent.router import _query_text
    from medgraph.retrieval.contracts import Query, Scope
    from medgraph.retrieval.graph import asks_about_versions
    from medgraph.understanding.knowledge import knowledge_index
    from medgraph.understanding.spec import understand

    rows = load_dev()
    pop = population(rows)
    gaps = [r for r in rows if r["answerability"] == "unanswerable_knowledge_gap"]
    knowledge = knowledge_index()
    questions = {json.loads(line)["question_id"]: json.loads(line)
                 for line in (QUESTIONS_DIR / "questions.jsonl").read_text(encoding="utf-8").splitlines()}
    methods, costs = build_methods(dense)
    specs = {r["question_id"]: understand(r["text"], knowledge) for r in pop + gaps}
    if dense:  # embed every query once, timed; ranking latencies below then exclude the embedding call
        embed_ms = []
        for r in pop + gaps:
            t = time.perf_counter()
            vector = methods["dense"].query_vector(_query_text(specs[r["question_id"]]))
            embed_ms.append((time.perf_counter() - t) * 1000)
            methods["dense_document"]._queries[_query_text(specs[r["question_id"]]).strip()] = vector
        costs["query_embedding_ms"] = {"median": round(statistics.median(embed_ms), 2),
                                       "p95": round(sorted(embed_ms)[int(0.95 * len(embed_ms)) - 1], 2),
                                       "queries": len(embed_ms)}
    effects: dict[str, Counter] = defaultdict(Counter)
    per_question: list[dict[str, Any]] = []
    results: dict[str, Any] = {}
    latencies: dict[str, list[float]] = defaultdict(list)
    by_method: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for protocol in ("runtime", "m05a"):
        for name, retriever in methods.items():
            scores = []
            for r in pop:
                spec = specs[r["question_id"]]
                include = True if protocol == "runtime" else r["intent_id"] in ("INT-06", "INT-08")
                t = time.perf_counter()
                out = retriever.retrieve(Query(_query_text(spec), spec), Scope(None, include), 20)
                if protocol == "runtime":
                    latencies[name].append((time.perf_counter() - t) * 1000)
                    kinds = {p.kind for x in out.results[:5] for p in x.provenance}
                    effects[name].update(k for k in kinds if k in ("entity_association", "graph_expansion",
                                                                    "document_lineage", "class_context"))
                    effects[name]["excluded_superseded"] += any(e.reason.startswith("superseded")
                                                                for e in out.excluded)
                docs = out.documents()
                sections = [(x.document_id, x.section) for x in out.results]
                s = score_question(docs, sections, gold(r), knowledge, asks_about_versions(spec))
                scores.append(s)
                per_question.append({"protocol": protocol, "method": name, "question_id": r["question_id"],
                                     "first": s["first"], "top5": docs[:5],
                                     "excluded": [e.document_id for e in out.excluded],
                                     "graph": [p.kind for x in out.results[:5] for p in x.provenance
                                               if p.kind in ("entity_association", "graph_expansion")]})
            by_method[(protocol, name)] = scores
            agg = aggregate(scores)
            cats: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
            for r, s in zip(pop, scores):
                q = questions[r["question_id"]]
                cats["intent"][r["intent_id"]].append(s)
                cats["reasoning_type"][r["reasoning_type"]].append(s)
                cats["difficulty"][r["difficulty"]].append(s)
                cats["wording"]["hand_or_seed" if q["generation_method"] != "frame_fill" else "frame_fill"].append(s)
                cats["relevant_documents"]["1" if len(gold(r)["grades"]) == 1 else "2+"].append(s)
            agg["categories"] = {c: {v: {"n": len(ss), "hit@1": _ratio(sum(x["hit@1"] for x in ss), len(ss)),
                                         "hit@5": _ratio(sum(x["hit@5"] for x in ss), len(ss)),
                                         "mrr": round(statistics.mean(x["rr"] for x in ss), 3)}
                                     for v, ss in sorted(vals.items())} for c, vals in cats.items()}
            results.setdefault(protocol, {})[name] = agg
    comparisons = {}
    for protocol in ("runtime", "m05a"):
        base = by_method[(protocol, "bm25")]
        comparisons[protocol] = {name: paired(base, by_method[(protocol, name)]) for name in methods if name != "bm25"}
        if dense:  # graph-enhanced methods against the same base with the version policy only
            for b in ("bm25", "dense", "hybrid"):
                ref = by_method[(protocol, f"{b}+version")]
                for name in (f"{b}+version+entity_promote", f"{b}+version+entity_promote+associate",
                             f"{b}+version+entity_promote+lineage", f"{b}+version+entity_promote+lineage+doc_class",
                             f"{b}+version+lineage+doc_class"):
                    comparisons[protocol][f"{name} vs {b}+version"] = paired(ref, by_method[(protocol, name)])
            comparisons[protocol]["dense+version vs bm25+version"] = paired(
                by_method[(protocol, "bm25+version")], by_method[(protocol, "dense+version")])
            comparisons[protocol]["hybrid+version vs bm25+version"] = paired(
                by_method[(protocol, "bm25+version")], by_method[(protocol, "hybrid+version")])
    gap_report = {}
    for name in ("bm25", "dense", "hybrid", "bm25+version+entity_promote+lineage+doc_class",
                 "dense+version+entity_promote+lineage+doc_class", "dense+version+lineage+doc_class"):
        if name not in methods:
            continue
        retriever = methods[name]
        top_scores: dict[str, list[float]] = {"answerable": [], "gap": []}
        returned_any = 0
        for group, rs in (("answerable", pop), ("gap", gaps)):
            for r in rs:
                spec = specs[r["question_id"]]
                out = retriever.retrieve(Query(_query_text(spec), spec), Scope(), 5)
                top = out.results[0].score if out.results else 0.0
                top_scores[group].append(top)
                if group == "gap" and out.results:
                    returned_any += 1
        gap_report[name] = {"gap_questions": len(gaps), "gap_questions_with_results": returned_any,
                            "auroc_top_score_answerable_vs_gap": auroc(top_scores["answerable"], top_scores["gap"]),
                            "median_top_score": {k: round(statistics.median(v), 4) for k, v in top_scores.items()}}
    return {
        "results": results,
        "paired_vs_bm25": comparisons,
        "knowledge_gaps": gap_report,
        "graph_effects_runtime": {n: dict(c) for n, c in effects.items()},
        "costs": costs | {"query_latency_ms": {n: {"median": round(statistics.median(v), 3),
                                                   "p95": round(sorted(v)[int(0.95 * len(v)) - 1], 3)}
                                               for n, v in latencies.items()}},
        "per_question": per_question,
        "methods": {n: m.describe() for n, m in methods.items()},
    }


ANALYSIS_PAIRS = [
    ("bm25+version+entity_promote+lineage+doc_class", "dense+version+entity_promote+lineage+doc_class"),
    ("bm25+version+entity_promote+lineage+doc_class", "hybrid+version+entity_promote+lineage+doc_class"),
    ("bm25+version+entity_promote", "dense+version+entity_promote"),
    ("bm25+version+entity_promote", "bm25+version+entity_promote+lineage"),
    ("bm25+version+entity_promote+lineage", "bm25+version+entity_promote+lineage+doc_class"),
    ("dense", "dense_document"),
]


def analyze(run_dir: Path) -> dict[str, Any]:
    """Subsets and extra pairs from a saved run (no re-ranking)."""
    from medgraph.retrieval.graph import named_documents, requested_class
    from medgraph.understanding.knowledge import knowledge_index
    from medgraph.understanding.spec import understand

    knowledge = knowledge_index()
    pop = population(load_dev())
    rows = {r["question_id"]: r for r in pop}
    named = {q for q, r in rows.items() if named_documents(understand(r["text"], knowledge), knowledge)}
    classed = {q for q, r in rows.items() if requested_class(r["text"])}
    subsets = {"names_a_document": named, "asks_for_a_document_class": classed,
               "neither (untouched by mechanisms tuned on dev)": set(rows) - named - classed, "all": set(rows)}
    per = [json.loads(line) for line in (run_dir / "per_question.jsonl").read_text(encoding="utf-8").splitlines()]
    runtime: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for p in per:
        if p["protocol"] == "runtime":
            runtime[p["method"]][p["question_id"]] = p

    def s(p: dict[str, Any]) -> dict[str, Any]:
        return {"hit@1": p["first"] == 1, "rr": 0.0 if p["first"] is None else 1 / p["first"]}

    table = {}
    for name, by_q in runtime.items():
        table[name] = {}
        for label, ids in subsets.items():
            xs = [s(by_q[q]) for q in sorted(ids)]
            table[name][label] = {"n": len(xs), "hit@1": _ratio(sum(x["hit@1"] for x in xs), len(xs)),
                                  "mrr": round(statistics.mean(x["rr"] for x in xs), 3) if xs else None}
    pairs = {}
    for a, b in ANALYSIS_PAIRS:
        if a in runtime and b in runtime:
            for label in ("all", "neither (untouched by mechanisms tuned on dev)"):
                ids = sorted(subsets[label])
                pairs[f"{b} vs {a} [{label}]"] = paired([s(runtime[a][q]) for q in ids],
                                                         [s(runtime[b][q]) for q in ids])
    failures = {}
    for name in ("bm25+version+entity_promote+lineage+doc_class", "dense+version+entity_promote+lineage+doc_class"):
        if name in runtime:
            failures[name] = [{"question_id": q, "intent": rows[q]["intent_id"], "text": rows[q]["text"],
                               "relevant": sorted(gold(rows[q])["grades"]), "top3": p["top5"][:3], "first": p["first"]}
                              for q, p in sorted(runtime[name].items()) if p["first"] != 1]
    return {"run": run_dir.name, "subset_sizes": {k: len(v) for k, v in subsets.items()}, "subsets": table,
            "paired": pairs, "top1_failures": failures}


def config(dense: bool) -> dict[str, Any]:
    from medgraph.api.readiness import STATE
    from medgraph.understanding.knowledge import knowledge_index

    manifest = json.loads((QUESTIONS_DIR / "corpus_manifest.json").read_text(encoding="utf-8"))
    status = _git("status", "--porcelain", "--", "backend/src", "data")
    cfg: dict[str, Any] = {
        "experiment": "mission05-retrieval/1",
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit": _git("rev-parse", "HEAD"),
        "uncommitted_source_changes": bool(status),
        "uncommitted_paths": status.splitlines(),
        "source_mode": STATE.check().source,
        "dataset_fingerprint": knowledge_index().fingerprint,
        "benchmark_fingerprint": manifest["fingerprints"]["benchmark"],
        "dev_partition_fingerprint": manifest["fingerprints"]["partitions"]["dev"],
        "population": "dev questions with intent INT-01/02/03/06/08, answerability answerable, partially_answerable "
                      "or superseded_only, with a document graded >= 2 (the Mission 05A population)",
        "query": "the question without the words that name systems, sites and IDs (router._query_text), "
                 "the same for every method",
        "protocols": {"runtime": "no annotation reaches retrieval (primary)",
                      "m05a": "superseded revisions excluded unless the annotated intent is INT-06/08"},
        "metrics": METRICS,
        "seeds": {"bootstrap": SEED, "resamples": BOOTSTRAP},
        "dense": dense,
    }
    if dense:
        from medgraph.retrieval.embeddings import OllamaEmbedder
        cfg["embedder"] = OllamaEmbedder().identity.as_dict()
    return cfg


def main() -> None:
    if "--analyze" in sys.argv:
        run_dir = OUT_DIR / sys.argv[sys.argv.index("--analyze") + 1]
        result = analyze(run_dir)
        (run_dir / "analysis.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
        for name, subsets in result["subsets"].items():
            print(f"{name:52}", "  ".join(f"{k[:8]} {v['mrr']}" for k, v in subsets.items()))
        return
    dense = "--no-dense" not in sys.argv
    cfg = config(dense)  # recorded before anything runs
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + cfg["commit"][:7]
    out = OUT_DIR / run_id
    out.mkdir(parents=True, exist_ok=False)  # never overwrite a run
    cfg["run_id"] = run_id
    cfg["command"] = "uv run python -m medgraph.evaluation.retrieval_experiment" + ("" if dense else " --no-dense")
    (out / "config.json").write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
    report = run(dense)
    per_question = report.pop("per_question")
    report["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    report["commit_at_finish"] = _git("rev-parse", "HEAD")
    (out / "results.json").write_text(json.dumps(report, indent=1, default=str) + "\n", encoding="utf-8")
    (out / "per_question.jsonl").write_text("".join(json.dumps(x) + "\n" for x in per_question), encoding="utf-8")
    table = report["results"]["runtime"]
    print(f"run {run_id} -> {out.relative_to(REPO) if out.is_relative_to(REPO) else out}")
    print(f"{'method':52} hit@1  hit@5  MRR   nDCG@5 compl@5 old>rel lat_ms")
    for name, r in table.items():
        lat = report["costs"]["query_latency_ms"][name]["median"]
        print(f"{name:52} {r['hit@1']['rate']:.3f}  {r['hit@5']['rate']:.3f}  {r['mrr']:.3f} {r['ndcg@5']:.3f}  "
              f"{r['complete@5']['rate']:.3f}   {r['older_revision_above']['n']:>3}    {lat}")


if __name__ == "__main__":
    main()
