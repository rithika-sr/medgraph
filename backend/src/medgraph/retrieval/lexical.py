"""BM25 behind the common contract. The ranking is the Mission 05A ``SectionIndex``, unchanged."""

from __future__ import annotations

import hashlib
from typing import Any

from medgraph.retrieval.contracts import Candidate, Provenance, Query, RetrievalRun, Scope, in_scope, rank
from medgraph.understanding.retrieval import B, INDEX_VERSION, K1, STOPWORDS, SectionIndex


def passages_fingerprint(index: SectionIndex) -> str:
    """Identity of the indexed passages: every retriever must report the same one."""
    h = hashlib.sha256()
    for p in index.passages:
        h.update(p.fingerprint.encode())
    return h.hexdigest()


class LexicalRetriever:
    name = "bm25"

    def __init__(self, index: SectionIndex) -> None:
        self.index = index
        self.knowledge = index.knowledge
        config = f"{INDEX_VERSION}|k1={K1}|b={B}|{passages_fingerprint(index)}"
        self.fingerprint = hashlib.sha256(config.encode()).hexdigest()

    def describe(self) -> dict[str, Any]:
        return {"method": self.name, "index_version": INDEX_VERSION, "k1": K1, "b": B,
                "unit": "section, with its document title", "passages": len(self.index.passages),
                "tokenizer": "lowercase [a-z0-9]+, stopwords removed, light suffix stripping",
                "stopwords": len(STOPWORDS), "passages_fingerprint": passages_fingerprint(self.index),
                "index_fingerprint": self.fingerprint}

    def candidates(self, query: Query, docs: set[str]) -> list[Candidate]:
        return [Candidate(h.passage, h.score, (Provenance("lexical", "matched: " + ", ".join(h.matched)),))
                for h in self.index.search(query.text, docs=docs)]

    def retrieve(self, query: Query, scope: Scope = Scope(), limit: int = 20) -> RetrievalRun:
        docs, excluded = in_scope(self.knowledge, scope)
        results = rank(self.candidates(query, docs), self.knowledge, self.name, limit)
        return RetrievalRun(self.name, results, excluded, self.knowledge.fingerprint, self.fingerprint,
                            self.describe())
