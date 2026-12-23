"""Bounded lexical retrieval over article and procedure sections (BM25, in memory).

The units are the labelled sections of the 25 knowledge articles and 12
service procedures in the verified rows (``KnowledgeIndex``); a document title
is indexed with each of its sections. There are no embeddings, no vector store,
no reranker and no external service. The index is built once per dataset
identity and never mixes versions.

A score ranks word overlap. It is not evidence that a passage answers a
question: what a passage says reaches an answer only as an exact quotation,
checked by the verifier, and its relevance is checked separately.
"""

from __future__ import annotations

import hashlib
import math
import re
import threading
from collections import Counter
from dataclasses import dataclass
from typing import Any

from medgraph.understanding.knowledge import DOCUMENT_CLASSES, Document, KnowledgeIndex

INDEX_VERSION = "bm25-sections/1"
K1, B = 1.2, 0.75
STOPWORDS = frozenset("""
a an and are as at be been but by can could did do does doing for from had has have how i if in into is it its
keep keeps me my no not of on or our should so that the their them then there these they this to too until up
us was we were what when where which while who why will with would you your any idea usually still much than
used get gets getting
""".split())
WORD_RE = re.compile(r"[a-z0-9]+")


def stem(word: str) -> str:
    """A light suffix stripper: enough to match 'rings'/'ring', 'replaced'/'replace'."""
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) - len(suffix) >= 4 and word.endswith(suffix) and not word.endswith("ss"):
            word = word[: -len(suffix)]
            break
    return word[:-1] if len(word) > 4 and word.endswith("e") else word


def terms(text: str) -> list[str]:
    return [stem(w) for w in WORD_RE.findall(text.casefold()) if w not in STOPWORDS]


@dataclass(frozen=True)
class Passage:
    doc: str
    section: str
    text: str
    terms: tuple[str, ...]

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(f"{self.doc}\n{self.section}\n{self.text}".encode()).hexdigest()


@dataclass
class Hit:
    passage: Passage
    score: float
    matched: list[str]


class SectionIndex:
    def __init__(self, knowledge: KnowledgeIndex) -> None:
        self.knowledge = knowledge
        self.passages: list[Passage] = []
        for doc in sorted(knowledge.documents.values(), key=lambda d: d.id):
            title_terms = terms(doc.title)
            for label, text in doc.sections:
                self.passages.append(Passage(doc.id, label, text, tuple(title_terms + terms(text))))
        self.df = Counter(t for p in self.passages for t in set(p.terms))
        self.avg = sum(len(p.terms) for p in self.passages) / max(1, len(self.passages))

    @property
    def identity(self) -> dict[str, Any]:
        return self.knowledge.identity

    def idf(self, term: str) -> float:
        n, df = len(self.passages), self.df.get(term, 0)
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def score(self, query: list[str], passage: Passage) -> tuple[float, list[str]]:
        tf = Counter(passage.terms)
        total, matched = 0.0, []
        for t in dict.fromkeys(query):
            f = tf.get(t, 0)
            if f:
                matched.append(t)
                total += self.idf(t) * f * (K1 + 1) / (f + K1 * (1 - B + B * len(passage.terms) / self.avg))
        return total, matched

    def search(self, query: str, *, docs: set[str] | None = None, sections: set[str] | None = None) -> list[Hit]:
        q = terms(query)
        hits = []
        for p in self.passages:
            if docs is not None and p.doc not in docs:
                continue
            if sections is not None and p.section not in sections:
                continue
            s, matched = self.score(q, p)
            if s > 0:
                hits.append(Hit(p, round(s, 4), matched))
        return sorted(hits, key=lambda h: (-h.score, h.passage.doc, h.passage.section))


def scope_documents(knowledge: KnowledgeIndex, entity_id: str | None, document_types: list[str] | None,
                    include_superseded: bool) -> set[str]:
    """Documents in scope: about the entity (a part, or any part of a system), of the types, current or not."""
    docs: list[Document] = list(knowledge.documents.values())
    if entity_id is not None:
        targets = {entity_id} | set(knowledge.parts_of_system.get(entity_id, []))
        docs = [d for d in docs if d.about & targets]
    if document_types:
        docs = [d for d in docs if d.class_name in document_types]
    if not include_superseded:
        docs = [d for d in docs if d.current]
    return {d.id for d in docs}


_lock = threading.Lock()
_cached: SectionIndex | None = None


def section_index() -> SectionIndex:
    """The section index of the verified source, rebuilt only when the dataset identity changes."""
    global _cached
    from medgraph.understanding.knowledge import knowledge_index

    knowledge = knowledge_index()
    with _lock:
        if _cached is None or _cached.knowledge is not knowledge:
            _cached = SectionIndex(knowledge)
        return _cached


__all__ = ["DOCUMENT_CLASSES", "INDEX_VERSION", "Hit", "Passage", "SectionIndex", "scope_documents",
           "section_index", "terms"]
