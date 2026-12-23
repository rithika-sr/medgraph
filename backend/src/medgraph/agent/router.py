"""Deterministic-first routing (ADR 0008).

A question the QuestionSpec reads with confidence is answered here, without a
model: the route calls the registered tools through the request's
``ToolRunner`` (same validation, ledger and trace as the model), builds typed
claims that cite the exact evidence items the tools returned, and hands them
to the same verifier and renderer. A route proposes claims; it never decides
that they are true.

Routes: out of scope, lookup (including an ID or model name that is not in
the dataset), class membership, one relationship in one direction (list or
count), equipment documents (cause, fix, checks), document versions, and
clarification for an ambiguous reference. Anything else returns ``None`` and
goes to the model-assisted path.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from medgraph.agent.runner import ToolRunner
from medgraph.agent.tools import RELATIONSHIP_PREDICATES, ToolArgumentError
from medgraph.understanding.compose import ORDERED_ATTRIBUTES, GraphQuery
from medgraph.understanding.knowledge import KnowledgeIndex
from medgraph.understanding.resolve import ID_PREFIXES, Reference, singular, tokens
from medgraph.understanding.spec import QuestionSpec
from medgraph.verification.contracts import Claim
from medgraph.verification.ledger import EvidenceLedger
from medgraph.verification.plan import AnswerPlan
from medgraph.verification.trusted import ATTRIBUTES, TrustedView

MIN_MATCHED_TERMS = 2  # a retrieved section must share at least this many query terms to be used
MAX_LOOKUP_FACTS = 10
OPTIONAL_SECTIONS = {"Checks"}  # asked for with a how-to question, not required for a complete answer


@dataclass
class Routed:
    name: str
    plan: AnswerPlan | None
    reason: str
    prefix: str = ""
    gaps: list[str] = field(default_factory=list)
    completeness: dict[str, Any] | None = None


class _Fallback(Exception):
    """The route cannot answer with confidence: use the model-assisted path."""


@dataclass
class Context:
    spec: QuestionSpec
    runner: ToolRunner
    ledger: EvidenceLedger
    view: TrustedView
    index: KnowledgeIndex
    claims: list[Claim] = field(default_factory=list)

    def call(self, tool: str, **args: Any) -> tuple[dict[str, Any], list[str]]:
        try:
            return self.runner.call(tool, {k: v for k, v in args.items() if v is not None}, origin="route")
        except ToolArgumentError as exc:
            raise _Fallback(f"route tool call refused: {exc}") from None

    def claim(self, claim_type: str, subject: str, refs: list[str], **fields: Any) -> Claim:
        c = Claim(claim_id=f"C{len(self.claims) + 1}", claim_type=claim_type, subject=subject,
                  evidence_refs=refs, dataset_identity=self.view.fingerprint, **fields)
        self.claims.append(c)
        return c

    # --- evidence lookups among the items one call returned ------------------------

    def items(self, ids: list[str], kind: str) -> list:
        return [e for e in (self.ledger.get(i) for i in ids) if e and e.evidence_type == kind]

    def listing(self, ids: list[str], subject: str, predicate: str, direction: str):
        for e in self.items(ids, "listing"):
            c = e.content
            if (c["subject"], c["predicate"], c["direction"]) == (subject, predicate, direction):
                return e
        return None

    def fact(self, ids: list[str], s: str, p: str, o: str):
        for e in self.items(ids, "fact"):
            if (e.content["s"], e.content["p"], e.content["o"]) == (s, p, o):
                return e
        return None

    def section(self, ids: list[str], doc: str, label: str):
        for e in self.items(ids, "document_section"):
            if e.content["doc"] == doc and e.content["section"] == label:
                return e
        return None

    def outline(self, ids: list[str], doc: str):
        for e in self.items(ids, "document_outline"):
            if e.content["doc"] == doc:
                return e
        return None


def _class_for(ref: Reference) -> str:
    return ref.class_name or ID_PREFIXES.get((ref.entity_id or "").split("-")[0], "Part")


def _plan(kind: str = "answer", claims: list[Claim] | None = None, **kw: Any) -> AnswerPlan:
    return AnswerPlan(kind=kind, claims=list(claims or []), **kw)


# --- routes ------------------------------------------------------------------------


def _not_found(ctx: Context, ref: Reference) -> Routed:
    """An ID the user named that the dataset does not have: look it up, report it missing."""
    result, ids = ctx.call("get_entity", class_name=_class_for(ref), entity_id=ref.entity_id)
    absence = ctx.items(ids, "absence")
    if not absence:
        raise _Fallback("the not-found lookup returned something")
    ctx.claim("nonexistence", ref.entity_id or "", [absence[0].evidence_id])
    return Routed("not_found", _plan("not_found", ctx.claims, subject=ref.entity_id), "the ID is not in the dataset",
                  completeness={"status": "complete", "asked": ["whether the entity exists"], "missing": []})


def _unknown_name(ctx: Context, ref: Reference) -> Routed:
    """A model-style name no system has: search for its most specific part, report no match."""
    codes = re.findall(r"[A-Z]{1,4}-\d{1,4}", ref.text)
    query = codes[-1] if codes else ref.text
    result, ids = ctx.call("search_entities", query=query[:100])
    miss = ctx.items(ids, "no_match")
    if not miss:
        raise _Fallback(f"a search for {query!r} matched entities")
    ctx.claim("name_not_found", ref.text, [miss[0].evidence_id], object=query)
    return Routed("name_not_found", _plan("not_found", ctx.claims), "the name matches no entity",
                  completeness={"status": "complete", "asked": ["whether the entity exists"], "missing": []})


def _lookup(ctx: Context, ref: Reference) -> Routed:
    eid, cls = ref.entity_id or "", _class_for(ref)
    result, ids = ctx.call("get_entity", class_name=cls, entity_id=eid)
    records = ctx.items(ids, "entity_record")
    if not records:
        raise _Fallback("the lookup returned no record")
    record = records[0]
    ctx.claim("existence", eid, [record.evidence_id])
    for name in ATTRIBUTES.get(cls, ()):
        value = record.content["fields"].get(name)
        if value is not None:
            ctx.claim("attribute", eid, [record.evidence_id], predicate=name, object=value)
    outgoing = [f for f in ctx.items(ids, "fact") if f.content["s"] == eid]
    for fact in outgoing[:MAX_LOOKUP_FACTS]:
        c = fact.content
        ctx.claim("relationship", c["s"], [fact.evidence_id], predicate=c["p"], object=c["o"], basis="stated")
    gaps = []
    if len(outgoing) > MAX_LOOKUP_FACTS:
        gaps.append(f"{eid} has more related facts than are shown here.")
    return Routed("lookup", _plan("answer", ctx.claims), "one named entity", gaps=gaps,
                  completeness={"status": "complete", "asked": ["the entity's record"], "missing": []})


def _classification(ctx: Context, ref: Reference, target: str) -> Routed:
    eid, cls = ref.entity_id or "", _class_for(ref)
    result, ids = ctx.call("reason_about", class_name=cls, entity_id=eid)
    listing = ctx.listing(ids, eid, "rdf:type", "outgoing")
    if listing is None or not listing.content["complete"]:
        raise _Fallback("no complete class listing")
    wanted = f"med:{target}"
    if wanted in listing.content["items"]:
        fact = ctx.fact(ids, eid, "rdf:type", wanted)
        ctx.claim("classification", eid, [fact.evidence_id if fact else listing.evidence_id], object=wanted)
        return Routed("classification", _plan("answer", ctx.claims), "class membership", prefix="Yes. ",
                      completeness={"status": "complete", "asked": [f"whether {eid} is a {target}"], "missing": []})
    ctx.claim("non_membership", eid, [listing.evidence_id], object=wanted)
    actual = f"med:{cls}"
    fact = ctx.fact(ids, eid, "rdf:type", actual)
    if fact is not None:
        ctx.claim("classification", eid, [fact.evidence_id], object=actual)
    return Routed("classification", _plan("answer", ctx.claims), "class membership", prefix="No. ",
                  completeness={"status": "complete", "asked": [f"whether {eid} is a {target}"], "missing": []})


def _relationship(ctx: Context, ref: Reference, predicate: str, direction: str, count: bool) -> Routed:
    eid, cls = ref.entity_id or "", _class_for(ref)
    if predicate not in RELATIONSHIP_PREDICATES:
        raise _Fallback(f"{predicate} is not a tool predicate")
    result, ids = ctx.call("get_relationship", class_name=cls, entity_id=eid, predicate=predicate,
                           direction=direction)
    listing = ctx.listing(ids, eid, predicate, direction)
    if listing is None:
        raise _Fallback("the relationship tool returned no listing")
    c = listing.content
    asked = [f"{direction} {predicate} of {eid}"]
    if c["total"] == 0:
        ctx.claim("no_relationship", eid, [listing.evidence_id], predicate=predicate, direction=direction)
    elif count:
        ctx.claim("count", eid, [listing.evidence_id], predicate=predicate, direction=direction, object=c["total"],
                  scope="exact")
    else:
        ctx.claim("collection", eid, [listing.evidence_id], predicate=predicate, direction=direction,
                  object=list(c["items"]), scope="complete" if c["complete"] else "subset")
        # Members inferred by a chain (R1) get their own claim, so the answer shows the proof.
        # Inverse facts (R2) restate a stated fact and are not repeated one by one.
        for item in c["items"]:
            s, o = (eid, item) if direction == "outgoing" else (item, eid)
            fact = ctx.fact(ids, s, predicate, o)
            if fact is not None and fact.content.get("rule") == "R1":
                ctx.claim("relationship", s, [fact.evidence_id], predicate=predicate, object=o, basis="inferred")
    gaps = [] if c["complete"] else [f"Only {len(c['items'])} of {c['total']} are listed."]
    return Routed("count" if count else "relationship", _plan("answer", ctx.claims),
                  "one relationship in one direction", gaps=gaps,
                  completeness={"status": "complete" if c["complete"] else "partial", "asked": asked,
                                "missing": [] if c["complete"] else ["items past the tool's list cap"]})


def _clarify(ctx: Context, ref: Reference) -> Routed:
    """Several entities fit and nothing in the question picks one: ask which."""
    words = set(re.findall(r"[a-z]+", ctx.spec.text.casefold()))
    shared = [w for w in re.findall(r"[a-z]+", ctx.index.labels[ref.candidates[0]].casefold())
              if w in words or w.rstrip("s") in words or w + "s" in words]
    query = shared[0] if shared else ctx.index.labels[ref.candidates[0]]
    result, ids = ctx.call("search_entities", query=query)
    found = {e.content["id"] for e in ctx.items(ids, "entity_mention")}
    for cand in ref.candidates:
        if cand not in found:
            ctx.call("get_entity", class_name=ctx.index.classes[cand], entity_id=cand)
    return Routed("clarification", _plan("clarify", options=list(ref.candidates)),
                  f"'{ref.text}' fits {len(ref.candidates)} entities on different systems",
                  completeness={"status": "not_started", "asked": [ctx.spec.text],
                                "missing": ["which entity is meant"]})


def _query_text(spec: QuestionSpec) -> str:
    """The question without the words that name systems and sites (they would match every title)."""
    text = spec.text
    for r in sorted((r for r in spec.references if r.span and r.kind in ("system", "site", "id")),
                    key=lambda r: -r.span[0]):
        text = text[: r.span[0]] + " " + text[r.span[1]:]
    return re.sub(r"\s+", " ", text).strip()[:200] or spec.text[:200]


def _context_system(spec: QuestionSpec, index: KnowledgeIndex) -> str | None:
    for r in spec.references:
        if r.status == "resolved" and r.entity_id and index.classes.get(r.entity_id) == "ProductSystem":
            return r.entity_id
    return None


SYMPTOM_SECTIONS = ("Symptom", "Purpose")  # where a document states the problem it is for


def _retrieve_part(ctx: Context, system: str | None) -> tuple[str, list[str]]:
    """Find the documented problem the question describes. Returns (part, evidence for the matched passage).

    Only a Symptom (article) or Purpose (procedure) section can identify the
    problem, and it must share at least MIN_MATCHED_TERMS words with the question.
    """
    result, ids = ctx.call("search_knowledge", query=_query_text(ctx.spec), entity_id=system, limit=5)
    matches = []
    for r in result.get("results", []):
        sections = [s for s in r["sections"] if s["section"] in SYMPTOM_SECTIONS
                    and len(s["matched_terms"]) >= MIN_MATCHED_TERMS]
        if sections:
            matches.append((max(s["score"] for s in sections), r, max(sections, key=lambda s: s["score"])))
    if not matches:
        raise _Fallback("no Symptom or Purpose section matched the description well enough")
    matches.sort(key=lambda m: (-m[0], m[1]["doc"]))
    score, top, best = matches[0]
    about = [a["id"] for a in top["about"] if ctx.index.classes.get(a["id"]) == "Part"]
    if len(about) != 1:
        raise _Fallback("the matching document is not about exactly one part")
    for other_score, other, _ in matches[1:]:
        other_about = {a["id"] for a in other["about"]}
        if other_score >= score and about[0] not in other_about:
            raise _Fallback("documents about two different parts match equally well")
    passage = ctx.section(ids, top["doc"], best["section"])
    refs = [passage.evidence_id] if passage else []
    if passage is not None:
        ctx.claim("quotation", top["doc"], refs, predicate=best["section"], object=best["text"])
    return about[0], refs


def _sections_wanted(spec: QuestionSpec) -> tuple[list[str], list[str]]:
    sections = spec.requested.sections or ["Resolution"]
    required = [s for s in sections if not (s in OPTIONAL_SECTIONS and "Resolution" in sections)]
    optional = [s for s in sections if s not in required]
    return required, optional


def _document_listings(ctx: Context, part: str) -> tuple[list[str], list[str]]:
    """Every document about the part (all revisions), and the listing evidence IDs."""
    docs: list[str] = []
    refs: list[str] = []
    for predicate in ("med:documents", "med:appliesTo"):
        result, ids = ctx.call("get_relationship", class_name="Part", entity_id=part, predicate=predicate,
                               direction="incoming")
        listing = ctx.listing(ids, part, predicate, "incoming")
        if listing is None or not listing.content["complete"]:
            raise _Fallback(f"no complete {predicate} listing for {part}")
        refs.append(listing.evidence_id)
        docs += listing.content["items"]
    return sorted(set(docs)), refs


def _fetch(ctx: Context, doc: str) -> list[str]:
    result, ids = ctx.call("get_entity", class_name=ctx.index.classes[doc], entity_id=doc)
    return ids


def _documents(ctx: Context, head: str | None = None) -> Routed:
    """Documents about the part asked about, or about the part a documented symptom points to.

    ``head`` is the last word of a part phrase the dataset does not have: a
    symptom match then counts only if the matched part's name has that word,
    so "incubator heater" is never answered from the reagent pump article.
    """
    spec, index = ctx.spec, ctx.index
    ref = spec.subject
    system = _context_system(spec, index)
    part = ref.entity_id if ref is not None and ref.kind == "part" and ref.status == "resolved" else None
    if ref is not None and ref.kind == "part" and ref.status == "ambiguous":
        systems = {index.system_of_part.get(c) for c in ref.candidates}
        if system is None and len(systems) > 1:
            return _clarify(ctx, ref)
    lead: list[str] = []
    if part is None:
        part, lead = _retrieve_part(ctx, system)
        if head is not None and head not in {singular(t) for t in tokens(index.labels[part])}:
            raise _Fallback(f"the matched part's name does not have the word {head!r}")
    required, optional = _sections_wanted(spec)
    docs, listing_refs = _document_listings(ctx, part)
    asked = [f"{s} for {part}" for s in required]
    if not docs:
        for s in required:
            ctx.claim("no_section", part, list(listing_refs), predicate=s)
        return Routed("documents", _plan("answer", ctx.claims), "no document covers the part",
                      completeness={"status": "complete", "asked": asked, "missing": [],
                                    "unavailable": [f"no article or procedure covers {part}"]})
    current = [d for d in docs if index.documents[d].current]
    fetched = {d: _fetch(ctx, d) for d in current}
    missing: list[str] = []
    answered: list[str] = []
    for s in required + optional:
        quoted = False
        for d in current:
            ev = ctx.section(fetched[d], d, s)
            if ev is not None:
                ctx.claim("quotation", d, [ev.evidence_id], predicate=s, object=ev.content["text"])
                quoted = True
        if quoted:
            answered.append(s)
        elif s in required:
            missing.append(s)
    unavailable = []
    if missing:
        for d in docs:
            if d not in fetched:
                fetched[d] = _fetch(ctx, d)
        for s in missing:
            older = [d for d in docs if d not in current and ctx.section(fetched[d], d, s) is not None]
            if older:
                newest = max(older, key=lambda d: (index.documents[d].published_on or "", d))
                ev = ctx.section(fetched[newest], newest, s)
                ctx.claim("quotation", newest, [ev.evidence_id], predicate=s, object=ev.content["text"])
                _superseded_by(ctx, newest)
                answered.append(s)
                continue
            outlines = [ctx.outline(fetched[d], d) for d in docs]
            ctx.claim("no_section", part, list(listing_refs) + [o.evidence_id for o in outlines if o], predicate=s)
            unavailable.append(f"no document about {part} has a {s} section")
    still_missing = [s for s in required if s not in answered]
    gaps = []
    if answered and still_missing:
        gaps = [f"The documents give no {s} for {part}." for s in still_missing]
    status = "partial" if (answered and still_missing) else "complete"
    reason = "documents about the part" if not lead else "a documented symptom matched, then its part's documents"
    return Routed("documents", _plan("answer", ctx.claims), reason, gaps=gaps,
                  completeness={"status": status, "asked": asked, "answered": answered,
                                "missing": still_missing if answered else [], "unavailable": unavailable})


def _superseded_by(ctx: Context, doc: str) -> list[str]:
    """Claims that the current revisions supersede ``doc``. Returns the current revision IDs."""
    result, ids = ctx.call("get_relationship", class_name=ctx.index.classes[doc], entity_id=doc,
                           predicate="med:supersedes", direction="incoming")
    current = [d.id for d in ctx.index.current_of(doc) if d.id != doc]
    for c in current:
        fact = ctx.fact(ids, c, "med:supersedes", doc)
        if fact is not None:
            ctx.claim("relationship", c, [fact.evidence_id], predicate="med:supersedes", object=doc)
    if not current:
        listing = ctx.listing(ids, doc, "med:supersedes", "incoming")
        if listing is not None:
            ctx.claim("no_relationship", doc, [listing.evidence_id], predicate="med:supersedes",
                      direction="incoming")
    return current


STILL_RE = re.compile(r"\bstill\b|\binterim\b|\bworkaround\b|\bcap\b|\blimit\b", re.IGNORECASE)


def _versions(ctx: Context) -> Routed:
    """Which revision is current for the part, and, for a "still ...?" question, the passage it is about."""
    spec, index = ctx.spec, ctx.index
    ref = spec.subject
    if ref is None or ref.kind != "part" or ref.status != "resolved":
        raise _Fallback("a version question needs one resolved part")
    part = ref.entity_id or ""
    articles = [d for d in index.docs_about(part) if d.class_name == "KnowledgeArticle"]
    if not articles:
        raise _Fallback("no article covers the part")
    passage_doc = None
    if STILL_RE.search(spec.text):
        result, ids = ctx.call("search_knowledge", query=_query_text(spec), entity_id=part,
                               include_superseded=True, limit=5)
        passages = [(s, r) for r in result.get("results", []) for s in r["sections"]]
        if passages:
            best, best_doc = max(passages, key=lambda p: (p[0]["score"], p[1]["doc"]))
            if len(best["matched_terms"]) >= MIN_MATCHED_TERMS:
                passage_doc = best_doc["doc"]
                ev = ctx.section(ids, passage_doc, best["section"])
                ctx.claim("quotation", passage_doc, [ev.evidence_id], predicate=best["section"],
                          object=best["text"])
                published = index.documents[passage_doc].published_on or ""
                later = [(s, r) for s, r in passages if s["section"] == "Revision note"
                         and r["doc"] != passage_doc and (index.documents[r["doc"]].published_on or "") > published
                         and len(s["matched_terms"]) >= MIN_MATCHED_TERMS]
                for s, r in sorted(later, key=lambda p: -p[0]["score"])[:2]:
                    note = ctx.section(ids, r["doc"], "Revision note")
                    ctx.claim("quotation", r["doc"], [note.evidence_id], predicate="Revision note",
                              object=s["text"])
    # The articles about the part (every revision), so the answer names what it is about; after any passage.
    result, ids = ctx.call("get_relationship", class_name="Part", entity_id=part, predicate="med:documents",
                           direction="incoming")
    listing = ctx.listing(ids, part, "med:documents", "incoming")
    if listing is not None and listing.content["total"]:
        ctx.claim("collection", part, [listing.evidence_id], predicate="med:documents", direction="incoming",
                  object=list(listing.content["items"]),
                  scope="complete" if listing.content["complete"] else "subset")
    current = sorted({c.id for d in articles for c in index.current_of(d.id)})
    for c in current:
        # Nothing supersedes the current revision; it supersedes the older ones.
        result, ids = ctx.call("get_relationship", class_name="KnowledgeArticle", entity_id=c,
                               predicate="med:supersedes", direction="both")
        incoming = ctx.listing(ids, c, "med:supersedes", "incoming")
        outgoing = ctx.listing(ids, c, "med:supersedes", "outgoing")
        if incoming is not None and incoming.content["total"] == 0:
            ctx.claim("no_relationship", c, [incoming.evidence_id], predicate="med:supersedes",
                      direction="incoming")
        if outgoing is not None and outgoing.content["total"]:
            ctx.claim("collection", c, [outgoing.evidence_id], predicate="med:supersedes", direction="outgoing",
                      object=list(outgoing.content["items"]),
                      scope="complete" if outgoing.content["complete"] else "subset")
        if passage_doc is not None and passage_doc != c:
            fetched = _fetch(ctx, c)
            for s in [s for s in (spec.requested.sections or ["Resolution"]) if s != "Checks"] or ["Resolution"]:
                sec = ctx.section(fetched, c, s)
                if sec is not None:
                    ctx.claim("quotation", c, [sec.evidence_id], predicate=s, object=sec.content["text"])
    return Routed("versions", _plan("answer", ctx.claims), "the current revision of the part's articles"
                  + (" and the passage asked about" if passage_doc else ""),
                  completeness={"status": "complete", "asked": ["which revision is current"], "missing": []})


COMPARE_WORD = {"criticality": "critical", "severity": "severe"}


def _listing_claims(ctx: Context, eid: str, predicate: str, direction: str, count: bool = False) -> dict[str, Any]:
    """One relationship listing as claims: a complete collection (and its count), or none. Returns the listing."""
    cls = ctx.index.classes.get(eid)
    if cls is None:
        raise _Fallback(f"{eid} is not in the verified rows")
    result, ids = ctx.call("get_relationship", class_name=cls, entity_id=eid, predicate=predicate,
                           direction=direction)
    listing = ctx.listing(ids, eid, predicate, direction)
    if listing is None or not listing.content["complete"]:
        raise _Fallback(f"no complete listing for {direction} {predicate} of {eid}")
    c = listing.content
    if c["total"] == 0:
        ctx.claim("no_relationship", eid, [listing.evidence_id], predicate=predicate, direction=direction)
    else:
        ctx.claim("collection", eid, [listing.evidence_id], predicate=predicate, direction=direction,
                  object=list(c["items"]), scope="complete")
        if count:
            ctx.claim("count", eid, [listing.evidence_id], predicate=predicate, direction=direction,
                      object=c["total"], scope="exact")
        for item in c["items"]:  # members inferred by a chain (R1) get their own claim, with the proof
            s, o = (eid, item) if direction == "outgoing" else (item, eid)
            fact = ctx.fact(ids, s, predicate, o)
            if fact is not None and fact.content.get("rule") == "R1":
                ctx.claim("relationship", s, [fact.evidence_id], predicate=predicate, object=o, basis="inferred")
    return c


def _compose(ctx: Context, query: GraphQuery) -> Routed:
    """Execute a typed graph query (understanding/compose.py) with read-only tool calls; every step is a claim."""
    if query.operation == "compare_attribute":
        attribute = query.attribute or ""
        for s in query.subjects:
            result, ids = ctx.call("get_entity", class_name=ctx.index.classes.get(s), entity_id=s)
            records = ctx.items(ids, "entity_record")
            if not records or records[0].content["fields"].get(attribute) is None:
                raise _Fallback(f"no {attribute} recorded for {s}")
            ctx.claim("attribute", s, [records[0].evidence_id], predicate=attribute,
                      object=records[0].content["fields"][attribute])
        word = COMPARE_WORD.get(attribute, attribute)
        asked = [f"the {attribute} of {s}" for s in query.subjects] + [f"whether one is more {word} than the other"]
        if attribute not in ORDERED_ATTRIBUTES:
            gap = (f"The dataset defines no order for {attribute} values (the ontology types {attribute} as plain "
                   f"text), so whether one is more {word} than the other is not stated.")
            return Routed("compare_attribute", _plan("answer", ctx.claims), f"two {attribute} values, no order",
                          gaps=[gap], completeness={"status": "partial", "asked": asked,
                                                    "missing": [f"an order of {attribute} values in the ontology"]})
        raise _Fallback(f"ordered comparison of {attribute} is not implemented")
    first = query.first
    assert first is not None
    if query.operation == "compare_relations":
        for s in query.subjects:
            _listing_claims(ctx, s, first.predicate, first.direction, count=True)
        return Routed("compare_relations", _plan("answer", ctx.claims),
                      f"{first.direction} {first.predicate} of two entities, side by side",
                      completeness={"status": "complete", "missing": [],
                                    "asked": [f"{first.direction} {first.predicate} of {s}" for s in query.subjects]})
    # traverse: subject -> first hop -> second hop(s) from each intermediate entity
    subject = query.subjects[0]
    middle = _listing_claims(ctx, subject, first.predicate, first.direction)["items"]
    if len(middle) > query.max_intermediate:
        raise _Fallback(f"{len(middle)} intermediate entities, more than the limit of {query.max_intermediate}")
    for m in middle:
        for hop in query.second:
            _listing_claims(ctx, m, hop.predicate, hop.direction)
    asked = [f"{first.direction} {first.predicate} of {subject}"] + \
        [f"{h.direction} {h.predicate} of each" for h in query.second]
    return Routed("traverse", _plan("answer", ctx.claims), "two relationship steps, each listed in full",
                  completeness={"status": "complete", "asked": asked, "missing": []})


def route(spec: QuestionSpec, runner: ToolRunner, ledger: EvidenceLedger, view: TrustedView,
          index: KnowledgeIndex) -> tuple[Routed | None, str]:
    """A routed answer plan, or (None, why) to use the model-assisted path."""
    ctx = Context(spec, runner, ledger, view, index)
    req = spec.requested
    subject = spec.subject
    try:
        if req.intent == "out_of_scope":
            return Routed("out_of_scope", _plan("out_of_scope"), "the question asks about clinical, drug, "
                          "price or staffing matters", completeness={"status": "complete", "asked": [],
                                                                    "missing": []}), ""
        if subject is not None and subject.kind == "id" and subject.status == "not_found":
            return _not_found(ctx, subject), ""
        if subject is not None and subject.kind == "name" and subject.status == "unresolved":
            return _unknown_name(ctx, subject), ""
        if subject is not None and subject.kind == "part" and subject.status == "unresolved":
            # A part phrase the dataset does not have: a documented symptom may still match; if not, say so.
            if req.intent in ("document", "versions"):
                words = tokens(subject.text)
                try:
                    return _documents(ctx, head=singular(words[-1]) if words else None), ""
                except _Fallback:
                    ctx.claims.clear()
            return _unknown_name(ctx, subject), ""
        if req.intent == "lookup" and subject is not None and subject.status == "resolved":
            return _lookup(ctx, subject), ""
        if req.intent == "classification" and subject is not None and subject.status == "resolved":
            if req.target_class is None:
                return None, "the class asked about is not in the ontology"
            return _classification(ctx, subject, req.target_class), ""
        if req.intent in ("relationship", "count") and subject is not None and subject.status == "resolved":
            return _relationship(ctx, subject, req.predicate or "", req.direction or "outgoing",
                                 req.intent == "count"), ""
        if req.intent == "compose" and req.query is not None:
            return _compose(ctx, req.query), ""
        if req.intent == "versions":
            return _versions(ctx), ""
        if req.intent == "document":
            return _documents(ctx), ""
        ambiguous = [r for r in spec.references if r.status == "ambiguous"
                     and len({index.system_of_part.get(c) for c in r.candidates}) > 1
                     and _context_system(spec, index) is None]
        if ambiguous and req.intent == "open":
            return _clarify(ctx, ambiguous[0]), ""
    except _Fallback as exc:
        return None, str(exc)
    return None, "no deterministic route reads this question"
