"""The common retrieval contract: one query in, ranked sections with provenance out.

A retriever ranks passages (document sections). Documents are ranked by their
best section. Every result says how it got there (``Provenance``): a lexical or
dense match, a fused list, an entity association in the graph, or a bounded
graph expansion with its path. Documents a version policy removed are listed
in ``RetrievalRun.excluded``, not silently dropped.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Any, Literal, Protocol

if TYPE_CHECKING:
    from medgraph.understanding.knowledge import KnowledgeIndex
    from medgraph.understanding.retrieval import Passage
    from medgraph.understanding.spec import QuestionSpec

ProvenanceKind = Literal["lexical", "dense", "fused", "entity_association", "graph_expansion", "document_lineage",
                         "class_context"]


@dataclass(frozen=True)
class Provenance:
    kind: ProvenanceKind
    detail: str
    path: tuple[str, ...] = ()  # graph path as "SUBJECT predicate OBJECT" steps, for graph kinds


@dataclass(frozen=True)
class Scope:
    """What may be returned. ``entity_id`` restricts to documents about the entity (or its parts)."""
    entity_id: str | None = None
    include_superseded: bool = True


@dataclass(frozen=True)
class Query:
    text: str
    spec: "QuestionSpec | None" = None  # the runtime reading of the question; graph mechanisms need it


@dataclass
class RetrievalResult:
    document_id: str
    section: str
    passage: str
    rank: int
    score: float
    method: str
    current: bool
    published_on: str | None
    provenance: list[Provenance] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["provenance"] = [asdict(p) | {"path": list(p.path)} for p in self.provenance]
        return out


@dataclass
class Exclusion:
    document_id: str
    reason: str


@dataclass
class RetrievalRun:
    method: str
    results: list[RetrievalResult]
    excluded: list[Exclusion]
    dataset_fingerprint: str | None
    index_fingerprint: str
    configuration: dict[str, Any]

    def documents(self) -> list[str]:
        """Document IDs in rank order, each once (by its best section)."""
        return list(dict.fromkeys(r.document_id for r in self.results))


class Retriever(Protocol):
    name: str

    def retrieve(self, query: Query, scope: Scope = Scope(), limit: int = 20) -> RetrievalRun: ...

    def describe(self) -> dict[str, Any]: ...


@dataclass(frozen=True)
class Candidate:
    """One scored passage before ranking; the internal currency of the retrievers."""
    passage: "Passage"
    score: float
    provenance: tuple[Provenance, ...]


def in_scope(knowledge: "KnowledgeIndex", scope: Scope) -> tuple[set[str], list[Exclusion]]:
    """Document IDs the scope allows, and the ones a version policy removed (with the reason)."""
    docs = set(knowledge.documents)
    excluded: list[Exclusion] = []
    if scope.entity_id is not None:
        targets = {scope.entity_id} | set(knowledge.parts_of_system.get(scope.entity_id, []))
        docs = {d for d in docs if knowledge.documents[d].about & targets}
    if not scope.include_superseded:
        for d in sorted(docs):
            doc = knowledge.documents[d]
            if not doc.current:
                excluded.append(Exclusion(d, "superseded by " + ", ".join(sorted(doc.superseded_by))))
        docs = {d for d in docs if knowledge.documents[d].current}
    return docs, excluded


def rank(candidates: list[Candidate], knowledge: "KnowledgeIndex", method: str,
         limit: int) -> list[RetrievalResult]:
    """Sort by score, then document ID and section label (deterministic ties), and number from 1."""
    ordered = sorted(candidates, key=lambda c: (-c.score, c.passage.doc, c.passage.section))[:limit]
    out = []
    for i, c in enumerate(ordered, start=1):
        doc = knowledge.documents[c.passage.doc]
        out.append(RetrievalResult(c.passage.doc, c.passage.section, c.passage.text, i, round(c.score, 6), method,
                                   doc.current, doc.published_on, list(c.provenance)))
    return out
