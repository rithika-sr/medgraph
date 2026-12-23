"""Conventional hybrid retrieval: reciprocal rank fusion (RRF) of two ranked section lists.

BM25 scores and cosine similarities are on different scales, so they are not
added. RRF uses ranks only: score = sum over lists of 1 / (k + rank). A
section found by both lists gets both terms. k = 60 is the value from the
original RRF paper and was not tuned here; the depth (how many sections each
list contributes) is 20, more than the 165-section corpus needs for recall@5.
"""

from __future__ import annotations

from typing import Any

from medgraph.retrieval.contracts import (Candidate, Provenance, Query, Retriever, RetrievalRun, Scope, in_scope,
                                          rank)

RRF_K = 60
DEPTH = 20


class FusedRetriever:
    def __init__(self, first: Retriever, second: Retriever, k: int = RRF_K, depth: int = DEPTH) -> None:
        self.first, self.second, self.k, self.depth = first, second, k, depth
        self.name = f"rrf({first.name},{second.name})"
        self.knowledge = first.knowledge  # type: ignore[attr-defined]
        self.fingerprint = f"rrf/k={k}/depth={depth}/{first.fingerprint[:12]}+{second.fingerprint[:12]}"  # type: ignore[attr-defined]

    def describe(self) -> dict[str, Any]:
        return {"method": self.name, "fusion": "reciprocal rank fusion", "k": self.k, "depth": self.depth,
                "inputs": [self.first.describe(), self.second.describe()], "index_fingerprint": self.fingerprint,
                "deduplication": "by section; documents ranked by their best section",
                "ties": "fused score, then document ID, then section label"}

    def retrieve(self, query: Query, scope: Scope = Scope(), limit: int = 20) -> RetrievalRun:
        docs, excluded = in_scope(self.knowledge, scope)
        runs = [self.first.retrieve(query, scope, self.depth), self.second.retrieve(query, scope, self.depth)]
        scores: dict[tuple[str, str], float] = {}
        ranks: dict[tuple[str, str], list[str]] = {}
        passages = {}
        for run in runs:
            for r in run.results:
                key = (r.document_id, r.section)
                scores[key] = scores.get(key, 0.0) + 1.0 / (self.k + r.rank)
                ranks.setdefault(key, []).append(f"{run.method} rank {r.rank}")
        for p in self.first.index.passages:  # type: ignore[attr-defined]
            passages[(p.doc, p.section)] = p
        candidates = [Candidate(passages[key], score, (Provenance("fused", "; ".join(ranks[key])),))
                      for key, score in scores.items() if key[0] in docs]
        return RetrievalRun(self.name, rank(candidates, self.knowledge, self.name, limit), excluded,
                            self.knowledge.fingerprint, self.fingerprint, self.describe())
