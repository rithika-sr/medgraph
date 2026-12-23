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
- ``expand``: one hop along ``dependsOn``, outgoing only, from a single
  resolved part, at most ``EXPAND_LIMIT`` documents, placed after the target
  documents. A dependency does not make its documents relevant; this is the
  mechanism most likely to hurt, and it is measured separately.

Graph expansion here only orders documents. It asserts and infers nothing,
and adds no fact to the graph or to the evidence ledger.
"""

from __future__ import annotations

from typing import Any, Literal

from medgraph.retrieval.contracts import (Exclusion, Provenance, Query, RetrievalResult, Retriever, RetrievalRun,
                                          Scope, in_scope)
from medgraph.understanding.knowledge import KnowledgeIndex

EntityMode = Literal["filter", "promote"] | None
EXPAND_LIMIT = 3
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


def asks_about_versions(spec: Any) -> bool:
    """Whether superseded revisions are wanted: a versions question or a question about replacement."""
    return spec.requested.intent == "versions" or spec.requested.predicate == "med:supersedes"


def _about_edge(knowledge: KnowledgeIndex, doc_id: str, part: str) -> str:
    predicate = "med:documents" if knowledge.documents[doc_id].class_name == "KnowledgeArticle" else "med:appliesTo"
    return f"{doc_id} {predicate} {part}"


class GraphRetriever:
    def __init__(self, base: Retriever, *, entity: EntityMode = None, associate: bool = False,
                 version: bool = False, expand: bool = False) -> None:
        self.base, self.entity, self.associate, self.version, self.expand = base, entity, associate, version, expand
        self.knowledge: KnowledgeIndex = base.knowledge  # type: ignore[attr-defined]
        parts = [f"entity={entity}"] + [n for n, on in (("associate", associate), ("version", version),
                                                        ("expand", expand)) if on]
        self.name = f"graph[{','.join(parts)}]({base.name})"
        self.fingerprint = f"{self.name}/{base.fingerprint[:12]}"  # type: ignore[attr-defined]

    def describe(self) -> dict[str, Any]:
        return {"method": self.name, "base": self.base.describe(), "entity": self.entity,
                "associate": self.associate, "version": self.version, "expand": self.expand,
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
        tparts, tpaths, single = targets(spec, k) if (self.entity or self.associate or self.expand) else (set(), [], None)
        about = {d for d in allowed if k.documents[d].about & tparts}
        if self.entity == "filter" and tparts:
            excluded += [Exclusion(d, "not about the equipment the question names") for d in sorted(allowed - about)]
            allowed = about
        base = self.base.retrieve(query, scope, BASE_DEPTH)
        results = [r for r in base.results if r.document_id in allowed]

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
        ordered = first + added + expanded + rest
        out = []
        for i, r in enumerate(ordered[:limit], start=1):
            r.rank, r.method = i, self.name
            out.append(r)
        return RetrievalRun(self.name, out, excluded, k.fingerprint, self.fingerprint, self.describe())
