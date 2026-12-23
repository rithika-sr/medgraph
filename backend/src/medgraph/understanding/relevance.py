"""Structural relevance: does a verified claim address what the QuestionSpec asks?

The verifier decides whether a claim is true. This module decides, for each
supported claim, whether it is on the question:

- ``core``: about the entity asked about, in the relationship and direction
  asked, of the class or section asked;
- ``supporting``: about that entity or a document about it, but not the thing
  asked (a record field shown with a lookup, the class a "No" rests on, the
  supersession behind a document answer). For a version question the
  supersession facts are the answer, so they are core;
- ``off_question``: about another entity, the opposite direction, another
  relationship, a class not asked about, or a not-found statement about an ID
  the user never named.

The checks are structural: entity IDs, predicates, directions, classes and
section labels. They do not judge whether prose reads as a good answer, and
they make no claim of general natural-language relevance. Off-question claims
are not shown in the answer text; they stay in ``claims`` for inspection.
"""

from __future__ import annotations

from typing import Any

from medgraph.understanding.spec import QuestionSpec
from medgraph.verification.contracts import ClaimResult
from medgraph.verification.ledger import EvidenceLedger
from medgraph.verification.trusted import TrustedView
from medgraph.verification.verifier import norm_class, norm_predicate

RELEVANCE_VERSION = "relevance/1"
DOC_PREDICATES = ("med:documents", "med:appliesTo")


def _anchors(spec: QuestionSpec, view: TrustedView, ledger: EvidenceLedger) -> tuple[set[str], set[str]]:
    """(entities the question is about, documents about them or found for this question)."""
    entities = {i for i in spec.mentioned_ids() if view.exists(i)}
    for e in list(entities):
        if view.class_of(e) == "ProductSystem":
            entities |= view.listing(e, "med:hasPart", "outgoing")
    docs = {e for e in entities if view.class_of(e) in ("KnowledgeArticle", "ServiceProcedure")}
    for e in entities:
        for p in DOC_PREDICATES:
            docs |= view.listing(e, p, "incoming")
    # Documents a knowledge search returned for this question, and their revisions.
    for ev in ledger.of_type("entity_mention"):
        if ev.tool == "search_knowledge":
            docs.add(ev.content["id"])
    for d in list(docs):
        docs |= view.listing(d, "med:supersedes", "incoming") | view.listing(d, "med:supersedes", "outgoing")
    # A document found for the question makes the equipment it covers part of the question too.
    for d in list(docs):
        for p in DOC_PREDICATES:
            entities |= view.listing(d, p, "outgoing")
    return entities, docs


def _ids(value: Any) -> set[str]:
    if isinstance(value, list):
        return {str(v) for v in value}
    return {str(value)} if value is not None else set()


def judge(result: ClaimResult, spec: QuestionSpec, entities: set[str], docs: set[str],
          view: TrustedView) -> tuple[str, str]:
    """(category, reason) for one supported claim."""
    c = result.claim
    t = c.claim_type
    req = spec.requested
    anchor = entities | docs
    subject = c.subject.strip() if isinstance(c.subject, str) else str(c.subject)

    if t == "nonexistence":
        if subject in spec.mentioned_ids():
            return "core", "the ID the question named"
        return "off_question", f"{subject} was not named in the question"
    if t == "name_not_found":
        names = {r.text.casefold() for r in spec.references if r.status == "unresolved"}
        if subject.casefold() in names:
            return "core", "the name the question used"
        return "off_question", "the question did not use this name"
    if not anchor:
        return "supporting", "the question names no entity to check against"

    if req.intent == "compose" and req.query is not None:
        return _judge_compose(result, req.query, view)

    if t in ("relationship", "collection", "count", "no_relationship"):
        predicate = norm_predicate(c.predicate)
        if t == "relationship":
            ends = {subject} | _ids(c.object)
        else:
            ends = {subject}
        if not ends & anchor:
            return "off_question", f"about {', '.join(sorted(ends))}, not the entity asked about"
        if req.predicate:
            inverse = view.ontology.inverse.get(req.predicate)
            target = spec.subject.entity_id if spec.subject else None
            if predicate == req.predicate:
                if t == "relationship":
                    ok = (req.direction == "outgoing" and subject == target) or \
                         (req.direction == "incoming" and target in _ids(c.object))
                else:
                    ok = subject == target and c.direction == req.direction
                if ok:
                    return "core", "the relationship and direction asked"
                return "off_question", "the opposite direction of the relationship asked"
            if predicate == inverse:
                if t == "relationship":
                    ok = (req.direction == "outgoing" and target in _ids(c.object)) or \
                         (req.direction == "incoming" and subject == target)
                else:
                    flip = {"outgoing": "incoming", "incoming": "outgoing"}[req.direction or "outgoing"]
                    ok = subject == target and c.direction == flip
                if ok:
                    return "core", "the inverse of the relationship asked, same meaning"
                return "off_question", "the opposite direction of the relationship asked"
            if predicate == "med:supersedes" and req.intent == "versions":
                return "supporting", "the revision history behind a version answer"
            return "off_question", f"{predicate} was not asked about"
        if req.intent == "versions" and predicate == "med:supersedes":
            # Which revision is current is what a version question asks; supersession is how the data says it.
            return "core", "which revision of a document about the entity is current"
        if req.intent == "document" and predicate == "med:supersedes":
            return "supporting", "the revision history of a document about the entity"
        return ("core" if req.intent in ("lookup", "open") else "supporting"), "about the entity asked about"

    if t in ("classification", "non_membership"):
        if subject not in anchor:
            return "off_question", f"about {subject}, not the entity asked about"
        if req.target_class:
            if norm_class(c.object) == norm_class(req.target_class):
                return "core", "the class asked about"
            return "supporting", "another class of the entity asked about"
        return ("core" if req.intent in ("lookup", "open") else "supporting"), "the class of the entity asked about"

    if t == "existence" and any(subject in r.candidates for r in spec.references if r.status == "ambiguous"):
        return "core", "one of the entities an ambiguous reference could mean"
    if t in ("existence", "attribute"):
        if subject not in anchor:
            return "off_question", f"about {subject}, not the entity asked about"
        return ("core" if req.intent in ("lookup", "open") else "supporting"), "a record of the entity asked about"

    if t in ("quotation", "no_section"):
        if subject not in anchor:
            return "off_question", f"{subject} is not about the entity asked about"
        section = (c.predicate or "").casefold()
        if req.sections and section and section not in {s.casefold() for s in req.sections}:
            if req.intent == "versions" or section in ("symptom", "revision note"):
                return "supporting", f"the {c.predicate} section of a document about the entity"
            return "supporting", f"a {c.predicate} section, not the section asked about"
        return "core", "a document section about the entity asked about"
    return "supporting", "not checked for this claim type"


def _judge_compose(result: ClaimResult, query: Any, view: TrustedView) -> tuple[str, str]:
    """A composed query: core when the claim is one of the planned hops from that hop's own sources."""
    c = result.claim
    subject = str(c.subject).strip()
    if c.claim_type == "attribute":
        if query.attribute and c.predicate == query.attribute and subject in query.subjects:
            return "core", f"the {query.attribute} of an entity compared"
        return "off_question", "an attribute the comparison is not about"
    if c.claim_type == "existence":
        return ("supporting", "a record of an entity compared") if subject in query.subjects else \
            ("off_question", f"{subject} is not compared")
    if c.claim_type not in ("collection", "count", "no_relationship", "relationship"):
        return "supporting", "not checked for this claim type"
    hops = []
    if query.first is not None:
        hops.append((query.first, set(query.subjects)))
        middle = set()
        for s in query.subjects:
            middle |= view.listing(s, query.first.predicate, query.first.direction)
        hops += [(h, middle) for h in query.second]
    predicate = norm_predicate(c.predicate)
    for hop, sources in hops:
        if predicate != hop.predicate:
            continue
        if c.claim_type == "relationship":
            ok = (subject in sources) if hop.direction == "outgoing" else bool(_ids(c.object) & sources)
        else:
            ok = subject in sources and c.direction == hop.direction
        if ok:
            return "core", f"a planned step: {hop.direction} {hop.predicate}"
    return "off_question", "not a step of the composed query"


def check(spec: QuestionSpec | None, results: list[ClaimResult], view: TrustedView,
          ledger: EvidenceLedger) -> dict[str, Any]:
    """Relevance of each supported claim, and of the answer as a whole."""
    if spec is None:
        return {"version": RELEVANCE_VERSION, "status": "not_checked", "claims": {}, "off_question": []}
    entities, docs = _anchors(spec, view, ledger)
    verdicts: dict[str, dict[str, str]] = {}
    for r in results:
        if r.status != "supported":
            continue
        category, reason = judge(r, spec, entities, docs, view)
        verdicts[r.claim.claim_id] = {"category": category, "reason": reason}
    core = [k for k, v in verdicts.items() if v["category"] == "core"]
    off = [k for k, v in verdicts.items() if v["category"] == "off_question"]
    if not verdicts:
        status = "not_checked"
    elif core and not off:
        status = "relevant"
    elif core:
        status = "partially_relevant"
    else:
        status = "not_relevant"
    return {"version": RELEVANCE_VERSION, "status": status, "claims": verdicts, "off_question": off,
            "scope": "structural: entities, predicates, directions, classes and sections only"}
