"""Graph-enhanced retrieval: a base retriever plus bounded, traceable graph mechanisms.

The mechanisms read the runtime ``QuestionSpec`` (what the question names,
resolved against the verified rows) and the asserted graph. They never read
evaluation annotations. Each can be switched on alone for ablation:

- ``entity``: the equipment the question names. Targets are the resolved
  parts; with no part, the parts of the resolved product system (``hasPart``).
  ``"filter"`` keeps only documents about a target (``documents`` /
  ``appliesTo``); ``"promote"`` moves them ahead of the others, keeping the
  base order inside each group. With no resolved target nothing changes.
- ``associate``: documents about a target that the base retriever did not
  find at all are added after the retrieved ones about the target, with the
  edge that links them as their path. Connectivity is not relevance: an
  associated document has score 0 and the verifier still needs a quotation.
- ``version``: superseded revisions are excluded unless the question asks
  about versions or replacements (``intent == "versions"`` or the
  ``med:supersedes`` relation). Exclusions are listed.
- ``lineage``: a document the question names by ID comes first, preceded by
  its current revision(s) found along ``supersedes``; a named superseded
  document stays eligible even under the version policy, since the question
  is about it. Other superseded revisions stay excluded.
- ``doc_class``: when the question asks for an article or a procedure (the
  ontology classes ``KnowledgeArticle`` and ``ServiceProcedure``), documents
  of that class move ahead of the others inside each group, in base order.
- ``expand``: one hop along ``dependsOn``, outgoing only, from a single
  resolved part, at most ``EXPAND_LIMIT`` documents, placed after the target
  documents. A dependency does not make its documents relevant; this is the
  mechanism most likely to hurt, and it is measured separately.

``lineage`` and ``doc_class`` were added after the first recorded run, from
its dev failures (named-document questions and "newest article on X"
questions); their dev numbers are therefore optimistic.

Graph expansion here only orders documents. It asserts and infers nothing,
and adds no fact to the graph or to the evidence ledger.
"""

from __future__ import annotations

import re
from collections import deque
from typing import Any, Literal

from medgraph.retrieval.contracts import (Exclusion, Provenance, Query, RetrievalResult, Retriever, RetrievalRun,
                                          Scope, in_scope)
from medgraph.understanding.knowledge import DOCUMENT_CLASSES, KnowledgeIndex

EntityMode = Literal["filter", "promote"] | None
EXPAND_LIMIT = 3
# What search_knowledge uses (Mission 05 dev experiment, ADR 0009). The version policy stays the tool's explicit
# include_superseded argument; association and dependency expansion showed no benefit and are off.
DEFAULT_TOOL_MECHANISMS: dict[str, Any] = {"entity": "promote", "lineage": True, "doc_class": True}
BASE_DEPTH = 200  # every passage of this corpus (165 sections), so promotion never loses a base candidate


def targets(spec: Any, knowledge: KnowledgeIndex) -> tuple[set[str], list[str], str | None]:
    """(target parts, the graph path for each, the single part when exactly one part was named)."""
    if spec is None:
        return set(), [], None
    resolved = [r for r in spec.references if r.status == "resolved" and r.entity_id]
    parts = sorted({r.entity_id for r in resolved if knowledge.classes.get(r.entity_id) == "Part"})
    if parts:
        return set(parts), [f"{p} named in the question" for p in parts], parts[0] if len(parts) == 1 else None
    systems = sorted({r.entity_id for r in resolved if knowledge.classes.get(r.entity_id) == "ProductSystem"})
    out: set[str] = set()
    paths = []
    for s in systems:
        for p in knowledge.parts_of_system.get(s, []):
            out.add(p)
            paths.append(f"{s} med:hasPart {p}")
    return out, paths, None


ARTICLE_RE = re.compile(r"\barticles?\b", re.IGNORECASE)
PROCEDURE_RE = re.compile(r"\bprocedures?\b", re.IGNORECASE)


def requested_class(text: str) -> str | None:
    """The document class a question asks for, when it names exactly one of the two."""
    article, procedure = bool(ARTICLE_RE.search(text)), bool(PROCEDURE_RE.search(text))
    if article != procedure:
        return "KnowledgeArticle" if article else "ServiceProcedure"
    return None


def named_documents(spec: Any, knowledge: KnowledgeIndex) -> list[str]:
    return sorted({r.entity_id for r in spec.references
                   if r.status == "resolved" and r.entity_id and knowledge.classes.get(r.entity_id) in DOCUMENT_CLASSES})


def supersedes_chain(knowledge: KnowledgeIndex, old: str, new: str) -> tuple[str, ...]:
    """The supersedes steps from ``new`` back to ``old`` (shortest), as "NEW med:supersedes OLD" strings."""
    prev: dict[str, str | None] = {old: None}
    todo = deque([old])
    while todo:
        d = todo.popleft()
        if d == new:
            break
        for nxt in sorted(knowledge.documents[d].superseded_by):
            if nxt not in prev:
                prev[nxt] = d
                todo.append(nxt)
    steps: list[str] = []
    d = new
    while prev.get(d) is not None:
        steps.append(f"{d} med:supersedes {prev[d]}")
        d = prev[d]  # type: ignore[assignment]
    return tuple(reversed(steps))


def asks_about_versions(spec: Any) -> bool:
    """Whether superseded revisions are wanted: a versions question or a question about replacement."""
    return spec.requested.intent == "versions" or spec.requested.predicate == "med:supersedes"


def _about_edge(knowledge: KnowledgeIndex, doc_id: str, part: str) -> str:
    predicate = "med:documents" if knowledge.documents[doc_id].class_name == "KnowledgeArticle" else "med:appliesTo"
    return f"{doc_id} {predicate} {part}"


class GraphRetriever:
    def __init__(self, base: Retriever, *, entity: EntityMode = None, associate: bool = False,
                 version: bool = False, expand: bool = False, lineage: bool = False, doc_class: bool = False) -> None:
        self.base, self.entity, self.associate, self.version, self.expand = base, entity, associate, version, expand
        self.lineage, self.doc_class = lineage, doc_class
        self.knowledge: KnowledgeIndex = base.knowledge  # type: ignore[attr-defined]
        parts = [f"entity={entity}"] + [n for n, on in (("associate", associate), ("version", version),
                                                        ("expand", expand), ("lineage", lineage),
                                                        ("doc_class", doc_class)) if on]
        self.name = f"graph[{','.join(parts)}]({base.name})"
        self.fingerprint = f"{self.name}/{base.fingerprint[:12]}"  # type: ignore[attr-defined]

    def describe(self) -> dict[str, Any]:
        return {"method": self.name, "base": self.base.describe(), "entity": self.entity,
                "associate": self.associate, "version": self.version, "expand": self.expand,
                "lineage": self.lineage, "doc_class": self.doc_class,
                "expand_edge": "med:dependsOn, outgoing, depth 1, asserted only", "expand_limit": EXPAND_LIMIT,
                "index_fingerprint": self.fingerprint}

    def retrieve(self, query: Query, scope: Scope = Scope(), limit: int = 20) -> RetrievalRun:
        k = self.knowledge
        spec = query.spec
        if spec is None:
            from medgraph.understanding.spec import understand
            spec = understand(query.text, k)
            query = Query(query.text, spec)
        include_superseded = scope.include_superseded
        if self.version and not asks_about_versions(spec):
            include_superseded = False
        scope = Scope(scope.entity_id, include_superseded)
        allowed, excluded = in_scope(k, scope)
        named = named_documents(spec, k) if self.lineage else []
        if named:  # a document the question names stays eligible, superseded or not
            allowed |= set(named)
            excluded = [e for e in excluded if e.document_id not in named]
        tparts, tpaths, single = targets(spec, k) if (self.entity or self.associate or self.expand) else (set(), [], None)
        about = {d for d in allowed if k.documents[d].about & tparts}
        if self.entity == "filter" and tparts:
            excluded += [Exclusion(d, "not about the equipment the question names") for d in sorted(allowed - about)]
            allowed = about
        base = self.base.retrieve(query, Scope(scope.entity_id, True) if named else scope, BASE_DEPTH)
        results = [r for r in base.results if r.document_id in allowed]
        best = {}
        for r in results:
            best.setdefault(r.document_id, r)

        def placed(doc_id: str, provenance: Provenance) -> RetrievalResult:
            """The document's best retrieved section, or its first section with score 0 when not retrieved."""
            doc = k.documents[doc_id]
            prior = best.get(doc_id)
            label, text = (prior.section, prior.passage) if prior else doc.sections[0]
            return RetrievalResult(doc_id, label, text, 0, prior.score if prior else 0.0, self.name, doc.current,
                                   doc.published_on, (prior.provenance if prior else []) + [provenance])

        lineage_block: list[RetrievalResult] = []
        for n in named:
            order = [d.id for d in sorted(k.current_of(n), key=lambda d: (d.published_on or "", d.id), reverse=True)]
            order += [n] if n not in order else []
            for d in order:
                if d in {r.document_id for r in lineage_block} or d not in allowed:
                    continue
                path = (f"{n} named in the question",) + (supersedes_chain(k, n, d) if d != n else ())
                why = "the named document" if d == n else "the current revision of the named document"
                lineage_block.append(placed(d, Provenance("document_lineage", why, path)))
        taken = {r.document_id for r in lineage_block}
        results = [r for r in results if r.document_id not in taken]

        def tag(r: RetrievalResult) -> RetrievalResult:
            part = sorted(k.documents[r.document_id].about & tparts)[0]
            path = tuple(p for p in tpaths if p.endswith(part))[:1] + (_about_edge(k, r.document_id, part),)
            r.provenance = r.provenance + [Provenance("entity_association", "about the named equipment", path)]
            return r

        first: list[RetrievalResult] = []
        rest: list[RetrievalResult] = []
        for r in results:
            (first if (self.entity == "promote" and r.document_id in about) else rest).append(r)
        if self.entity == "promote":
            first = [tag(r) for r in first]
        found = {r.document_id for r in results}
        added: list[RetrievalResult] = []
        if self.associate:
            for d in sorted(about - found):
                doc = k.documents[d]
                label, text = doc.sections[0]
                r = RetrievalResult(d, label, text, 0, 0.0, self.name, doc.current, doc.published_on, [])
                added.append(tag(r))
        expanded: list[RetrievalResult] = []
        if self.expand and single is not None:
            seen = {r.document_id for r in first + added}
            for q in k.depends_on.get(single, []):
                for doc in k.docs_about(q):
                    if doc.id in seen or doc.id not in allowed or len(expanded) >= EXPAND_LIMIT:
                        continue
                    seen.add(doc.id)
                    path = (f"{single} named in the question", f"{single} med:dependsOn {q}",
                            _about_edge(k, doc.id, q))
                    prior = next((r for r in rest if r.document_id == doc.id), None)
                    label, text = (prior.section, prior.passage) if prior else doc.sections[0]
                    expanded.append(RetrievalResult(doc.id, label, text, 0, prior.score if prior else 0.0,
                                                    self.name, doc.current, doc.published_on,
                                                    (prior.provenance if prior else []) +
                                                    [Provenance("graph_expansion", "a part the named part depends on",
                                                                path)]))
            rest = [r for r in rest if r.document_id not in {e.document_id for e in expanded}]
        wanted = requested_class(spec.text) if self.doc_class else None
        if wanted is not None:
            def by_class(block: list[RetrievalResult]) -> list[RetrievalResult]:
                hits = [r for r in block if k.documents[r.document_id].class_name == wanted]
                for r in hits:
                    r.provenance = r.provenance + [Provenance("class_context", f"a {wanted}, the class asked for")]
                return hits + [r for r in block if k.documents[r.document_id].class_name != wanted]
            first, added, expanded, rest = by_class(first), by_class(added), by_class(expanded), by_class(rest)
        ordered = lineage_block + first + added + expanded + rest
        out = []
        for i, r in enumerate(ordered[:limit], start=1):
            r.rank, r.method = i, self.name
            out.append(r)
        return RetrievalRun(self.name, out, excluded, k.fingerprint, self.fingerprint, self.describe())
