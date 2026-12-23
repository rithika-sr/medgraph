"""Deterministic claim verification.

``verify_claim(claim, ledger, view)`` decides one status for one claim. Support
needs both: evidence from this request's ledger that entails the claim, and the
verified dataset agreeing with that evidence. Rejection as ``contradicted``
needs a closed-world basis: a complete listing from a tool, a single-valued
record field, the dataset's entity index, or an ontology domain or range.
Without one, a claim that is not shown is ``insufficient_evidence``: it may
still be true.

No rule here calls a model, runs a query the model wrote, or reads files.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from medgraph.verification.contracts import (
    IMPLEMENTED_CLAIM_TYPES,
    KNOWN_UNSUPPORTED_CLAIM_TYPES,
    Claim,
    ClaimResult,
    Evidence,
)
from medgraph.verification.ledger import SECTION_LABELS, EvidenceLedger, split_sections
from medgraph.verification.trusted import ATTRIBUTES, TrustedView

VERIFIER_VERSION = "claim-verifier/1"
ID_RE = re.compile(r"^[A-Z]{2,5}-\d{3,4}$")
DOCUMENT_CLASSES = ("KnowledgeArticle", "ServiceProcedure")
F15_NOTE = ("A revision note states what a revision changed; whether the change appears in the "
            "document text is not checked (finding F-15).")


@dataclass
class Outcome:
    status: str
    reason: str
    used: list[Evidence] = field(default_factory=list)
    world: str | None = None
    proof: dict[str, Any] | None = None


class _Reject(Exception):
    def __init__(self, status: str, reason: str) -> None:
        super().__init__(reason)
        self.status, self.reason = status, reason


# --- normalisation -----------------------------------------------------------------


def norm_text(value: Any) -> str:
    """Whitespace, quote and case-insensitive comparison form of a value."""
    text = unicodedata.normalize("NFKC", str(value))
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", text).strip().casefold()


def norm_quote(value: Any) -> str:
    """Exact-quotation form: whitespace and quote marks only; case kept; trailing full stop dropped."""
    text = unicodedata.normalize("NFKC", str(value))
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    text = re.sub(r"\s+", " ", text).strip().strip('"').strip()
    return text[:-1] if text.endswith(".") else text


def norm_predicate(value: str | None) -> str | None:
    if value is None:
        return None
    v = value.strip()
    if v in ("rdf:type", "a", "type"):
        return "rdf:type"
    return v if ":" in v else f"med:{v}"


def norm_class(value: Any) -> str:
    v = str(value).strip()
    return v if v.startswith("med:") else f"med:{v}"


# --- entity references -------------------------------------------------------------


def resolve(ref: Any, ledger: EvidenceLedger) -> tuple[str, bool]:
    """A dataset ID for a reference. Returns (id, resolved_by_verifier).

    IDs are taken as written. A label is resolved only against entities a tool
    returned in this request: one match resolves, several are ambiguous, none
    is an invalid reference.
    """
    if not isinstance(ref, str) or not ref.strip():
        raise _Reject("invalid_reference", "the claim names no entity")
    text = ref.strip()
    if ID_RE.match(text):
        return text, False
    wanted = norm_text(text)
    hits = set()
    for ev in ledger.of_type("entity_mention") + ledger.of_type("entity_record"):
        c = ev.content
        labels = [c.get("label")] + [c.get("fields", {}).get(k) for k in ("name", "title", "model_name")]
        if any(label and norm_text(label) == wanted for label in labels):
            hits.add(c["id"])
    if len(hits) == 1:
        return hits.pop(), True
    if len(hits) > 1:
        raise _Reject("ambiguous", f"{text!r} matches {len(hits)} entities: {', '.join(sorted(hits))}")
    raise _Reject("invalid_reference", f"{text!r} is not an ID and matches no entity returned by a tool")


def require_entity(entity_id: str, view: TrustedView) -> None:
    if not view.exists(entity_id):
        raise _Reject("invalid_reference", f"{entity_id} is not an entity in the dataset")


# --- evidence search ---------------------------------------------------------------


class Pool:
    """Evidence the rules may use: the cited items first, then the rest of the ledger."""

    def __init__(self, claim: Claim, ledger: EvidenceLedger) -> None:
        self.ledger = ledger
        self.cited = [ledger.get(r) for r in claim.evidence_refs]

    def find(self, kind: str, pred) -> tuple[list[Evidence], bool]:
        cited = [e for e in self.cited if e and e.evidence_type == kind and pred(e.content)]
        if cited:
            return cited, True
        return self.ledger.find(kind, pred), False


def _listing(pool: Pool, subject: str, predicate: str, direction: str) -> Evidence | None:
    found, _ = pool.find("listing", lambda c: c["subject"] == subject and c["predicate"] == predicate
                         and c["direction"] == direction)
    # Prefer a complete listing when several tools returned one.
    found.sort(key=lambda e: not e.content["complete"])
    return found[0] if found else None


def _check_listing(ev: Evidence, view: TrustedView) -> None:
    """A listing must agree with the dataset, or the ledger cannot be trusted."""
    c = ev.content
    truth = view.listing(c["subject"], c["predicate"], c["direction"])
    if not set(c["items"]) <= truth or c["total"] != len(truth):
        raise _Reject("verification_error",
                      f"tool listing {ev.evidence_id} disagrees with the dataset for {c['subject']} {c['predicate']}")


# --- per-type rules ----------------------------------------------------------------


def _existence(claim: Claim, pool: Pool, view: TrustedView) -> Outcome:
    sid, _ = resolve(claim.subject, pool.ledger)
    if not view.exists(sid):
        return Outcome("contradicted", f"{sid} is not an entity in the dataset", world="closed")
    for kind in ("entity_record", "entity_mention"):
        hits, _ = pool.find(kind, lambda c: c["id"] == sid)
        if hits:
            return Outcome("supported", f"a tool returned {sid}", hits[:1], "closed")
    hits, _ = pool.find("fact", lambda c: sid in (c["s"], c["o"]))
    if hits:
        return Outcome("supported", f"a tool returned a fact about {sid}", hits[:1], "closed")
    return Outcome("insufficient_evidence", f"no tool in this request returned {sid}")


def _nonexistence(claim: Claim, pool: Pool, view: TrustedView) -> Outcome:
    sid = str(claim.subject).strip()
    if view.exists(sid):
        return Outcome("contradicted", f"{sid} is an entity in the dataset", world="closed")
    hits, _ = pool.find("absence", lambda c: c["id"] == sid)
    if hits:
        return Outcome("supported", f"a tool reported {sid} not found, and the dataset has no such ID",
                       hits[:1], "closed")
    return Outcome("insufficient_evidence", f"no tool in this request looked up {sid}")


def _classification(claim: Claim, pool: Pool, view: TrustedView) -> Outcome:
    sid, _ = resolve(claim.subject, pool.ledger)
    require_entity(sid, view)
    cls = norm_class(claim.object)
    known = set(view.ontology.superclasses) | {c for s in view.ontology.superclasses.values() for c in s}
    if cls not in known and cls[4:] not in view.entity_class.values():
        raise _Reject("invalid_reference", f"{cls} is not a class in the ontology")
    triple = (sid, "rdf:type", cls)
    source = view.fact_source(triple)
    facts, _ = pool.find("fact", lambda c: (c["s"], c["p"], c["o"]) == triple)
    used: list[Evidence] = facts[:1]
    if not facts:
        records, _ = pool.find("entity_record", lambda c: c["id"] == sid)
        mentions, _ = pool.find("entity_mention", lambda c: c["id"] == sid)
        base = (records or mentions)[:1]
        if not base:
            listing = _listing(pool, sid, "rdf:type", "outgoing")
            if listing is not None and listing.content["complete"]:
                _check_listing(listing, view)
                return Outcome("contradicted", f"the complete class listing of {sid} does not include {cls}",
                               [listing], "closed")
            return Outcome("insufficient_evidence", f"no tool in this request returned the class of {sid}")
        stated = norm_class(base[0].content["class"])
        if not view.ontology.is_a(stated, cls):
            return Outcome("contradicted", f"{sid} is a {stated}, which is not a {cls}", base, "closed")
        used = base
    if source is None:
        return Outcome("contradicted", f"the dataset does not type {sid} as {cls}", used, "closed")
    return _basis(claim, triple, source, used, view)


def _basis(claim: Claim, triple: tuple[str, str, str], source: str, used: list[Evidence],
           view: TrustedView) -> Outcome:
    if source == "asserted":
        if claim.basis == "inferred":
            return Outcome("contradicted", "the dataset states this fact; it is not inferred", used, "closed")
        return Outcome("supported", "stated in the dataset", used, "closed")
    ok, why, proof = view.check_proof(triple)
    if not ok:
        return Outcome("verification_error", f"the inference could not be re-derived: {why}", used, proof=proof)
    if claim.basis == "stated":
        return Outcome("contradicted", f"the dataset does not state this fact; it is inferred ({proof['rule']})",
                       used, "closed", proof)
    return Outcome("supported", f"inferred, {why} from asserted premises", used, "closed", proof)


def _attribute(claim: Claim, pool: Pool, view: TrustedView) -> Outcome:
    sid, _ = resolve(claim.subject, pool.ledger)
    require_entity(sid, view)
    cls = view.class_of(sid)
    name = (claim.predicate or "").strip()
    if name not in ATTRIBUTES.get(cls, ()):
        return Outcome("insufficient_evidence", f"the dataset records no attribute {name!r} for a {cls}", world="open")
    records, _ = pool.find("entity_record", lambda c: c["id"] == sid)
    if not records:
        return Outcome("insufficient_evidence", f"no tool in this request returned the record of {sid}")
    ev = records[0]
    value = ev.content["fields"].get(name)
    truth = (view.record(sid) or {}).get(name)
    if norm_text(value) != norm_text(truth if truth is not None else None):
        raise _Reject("verification_error", f"record {ev.evidence_id} disagrees with the dataset for {sid}.{name}")
    if value is None:
        return Outcome("insufficient_evidence", f"{sid}.{name} is empty in the dataset", [ev], "open")
    if norm_text(value) == norm_text(claim.object):
        return Outcome("supported", f"{sid}.{name} is {value}", [ev], "closed")
    return Outcome("contradicted", f"{sid}.{name} is {value}, not {claim.object}", [ev], "closed")


def _relationship(claim: Claim, pool: Pool, view: TrustedView) -> Outcome:
    predicate = norm_predicate(claim.predicate)
    if predicate == "rdf:type":
        return _classification(claim, pool, view)
    ont = view.ontology
    if predicate not in ont.object_properties:
        raise _Reject("unsupported_claim_type",
                      f"{claim.predicate!r} is not a relationship in the ontology; only its "
                      f"{len(ont.object_properties)} object properties can be checked")
    sid, _ = resolve(claim.subject, pool.ledger)
    oid, _ = resolve(claim.object, pool.ledger)
    require_entity(sid, view)
    require_entity(oid, view)
    s_cls, o_cls = f"med:{view.class_of(sid)}", f"med:{view.class_of(oid)}"
    if not ont.is_a(s_cls, ont.domain[predicate]):
        return Outcome("contradicted", f"{predicate} links a {ont.domain[predicate]}, but {sid} is a {s_cls}",
                       world="closed")
    if not ont.is_a(o_cls, ont.range[predicate]):
        return Outcome("contradicted", f"{predicate} points to a {ont.range[predicate]}, but {oid} is a {o_cls}",
                       world="closed")
    triple = (sid, predicate, oid)
    source = view.fact_source(triple)
    facts, _ = pool.find("fact", lambda c: (c["s"], c["p"], c["o"]) == triple)
    if not facts and predicate in ont.inverse:
        inverse = (oid, ont.inverse[predicate], sid)
        facts, _ = pool.find("fact", lambda c: (c["s"], c["p"], c["o"]) == inverse)
    if facts:
        if source is None:
            raise _Reject("verification_error", f"evidence {facts[0].evidence_id} is not a fact in the dataset")
        return _basis(claim, triple, source, facts[:1], view)
    for subject, direction, member in ((sid, "outgoing", oid), (oid, "incoming", sid)):
        listing = _listing(pool, subject, predicate, direction)
        if listing is None:
            continue
        _check_listing(listing, view)
        if member in listing.content["items"]:
            continue  # the matching fact item was handled above
        if listing.content["complete"]:
            return Outcome("contradicted",
                           f"the complete {direction} {predicate} listing of {subject} does not include {member}",
                           [listing], "closed")
        return Outcome("insufficient_evidence",
                       f"the {direction} {predicate} listing of {subject} was cut at {len(listing.content['items'])} "
                       f"of {listing.content['total']}", [listing], "open")
    return Outcome("insufficient_evidence", f"no tool in this request returned {predicate} facts for {sid} or {oid}",
                   world="open")


def _relation_args(claim: Claim, pool: Pool, view: TrustedView) -> tuple[str, str]:
    predicate = norm_predicate(claim.predicate)
    if predicate not in view.ontology.object_properties:
        raise _Reject("unsupported_claim_type", f"{claim.predicate!r} is not a relationship in the ontology")
    sid, _ = resolve(claim.subject, pool.ledger)
    require_entity(sid, view)
    return sid, predicate


def _no_relationship(claim: Claim, pool: Pool, view: TrustedView) -> Outcome:
    sid, predicate = _relation_args(claim, pool, view)
    listing = _listing(pool, sid, predicate, claim.direction)
    if listing is None:
        return Outcome("insufficient_evidence", f"no tool in this request listed {claim.direction} {predicate} for {sid}",
                       world="open")
    _check_listing(listing, view)
    if listing.content["total"] == 0:
        return Outcome("supported", f"{sid} has no {claim.direction} {predicate} facts in the dataset",
                       [listing], "closed")
    return Outcome("contradicted", f"{sid} has {listing.content['total']} {claim.direction} {predicate} facts",
                   [listing], "closed")


def _collection(claim: Claim, pool: Pool, view: TrustedView) -> Outcome:
    sid, predicate = _relation_args(claim, pool, view)
    raw = claim.object if isinstance(claim.object, list) else [claim.object]
    items = [resolve(x, pool.ledger)[0] for x in raw]
    for i in items:
        require_entity(i, view)
    scope = claim.scope or "subset"
    listing = _listing(pool, sid, predicate, claim.direction)
    if listing is None:
        return Outcome("insufficient_evidence", f"no tool in this request listed {claim.direction} {predicate} for {sid}",
                       world="open")
    _check_listing(listing, view)
    shown, complete = set(listing.content["items"]), listing.content["complete"]
    missing = [i for i in items if i not in shown]
    if scope == "complete":
        if not complete:
            return Outcome("insufficient_evidence",
                           f"the tool showed {len(shown)} of {listing.content['total']}; completeness cannot be confirmed",
                           [listing], "open")
        if set(items) == shown and len(items) == len(set(items)):
            return Outcome("supported", f"exactly the {len(shown)} {claim.direction} {predicate} items of {sid}",
                           [listing], "closed")
        extra = sorted(shown - set(items))
        parts = ([f"the listing also has {', '.join(extra)}"] if extra else []) + (
            [f"the listing does not have {', '.join(missing)}"] if missing else [])
        detail = "; ".join(parts) or "an item is repeated"
        return Outcome("contradicted", f"not the complete {claim.direction} {predicate} list of {sid}: {detail}",
                       [listing], "closed")
    if not missing:
        return Outcome("supported", f"each item is in the {claim.direction} {predicate} listing of {sid}",
                       [listing], "closed")
    if complete:
        return Outcome("contradicted", f"{', '.join(missing)} not in the complete listing", [listing], "closed")
    return Outcome("insufficient_evidence", f"{', '.join(missing)} not among the items shown", [listing], "open")


def _count(claim: Claim, pool: Pool, view: TrustedView) -> Outcome:
    sid, predicate = _relation_args(claim, pool, view)
    try:
        n = int(claim.object)
    except (TypeError, ValueError):
        raise _Reject("invalid_reference", f"count {claim.object!r} is not a whole number") from None
    if isinstance(claim.object, bool) or n < 0:
        raise _Reject("invalid_reference", f"count {claim.object!r} is not a whole number")
    scope = claim.scope or "exact"
    listing = _listing(pool, sid, predicate, claim.direction)
    if listing is None:
        return Outcome("insufficient_evidence", f"no tool in this request listed {claim.direction} {predicate} for {sid}",
                       world="open")
    _check_listing(listing, view)
    total = listing.content["total"]  # the tool reports how many items it cut, so the total is known
    if scope == "at_least":
        ok = total >= n
        return Outcome("supported" if ok else "contradicted", f"{sid} has {total} {claim.direction} {predicate} items",
                       [listing], "closed")
    if total == n:
        return Outcome("supported", f"{sid} has exactly {total} {claim.direction} {predicate} items", [listing], "closed")
    return Outcome("contradicted", f"{sid} has {total} {claim.direction} {predicate} items, not {n}", [listing], "closed")


def _quotation(claim: Claim, pool: Pool, view: TrustedView) -> Outcome:
    sid, _ = resolve(claim.subject, pool.ledger)
    require_entity(sid, view)
    if view.class_of(sid) not in DOCUMENT_CLASSES:
        raise _Reject("invalid_reference", f"{sid} is not an article or procedure")
    section = None
    if claim.predicate:
        matches = [s for s in SECTION_LABELS if s.casefold() == claim.predicate.strip().casefold()]
        if not matches:
            raise _Reject("invalid_reference", f"{claim.predicate!r} is not a section of an article or procedure")
        section = matches[0]
    quote = norm_quote(claim.object or "")
    if len(quote) < 3:
        raise _Reject("invalid_reference", "the quotation is empty")
    sections, _ = pool.find("document_section", lambda c: c["doc"] == sid and (section is None or c["section"] == section))
    if not sections:
        return Outcome("insufficient_evidence", f"no tool in this request returned the text of {sid}"
                       + (f" section {section}" if section else ""), world="open")
    body = (view.record(sid) or {}).get("body_text") or ""
    for ev in sections:
        if norm_quote(ev.content["text"]) not in re.sub(r"\s+", " ", body):
            raise _Reject("verification_error", f"section {ev.evidence_id} disagrees with the dataset text of {sid}")
        if quote in re.sub(r"\s+", " ", ev.content["text"]):
            reason = f"exact text of {sid} {ev.content['section']}"
            if ev.content["section"] == "Revision note":
                reason += ". " + F15_NOTE
            return Outcome("supported", reason, [ev], "closed")
    return Outcome("insufficient_evidence",
                   "not an exact quotation of the retrieved text; paraphrase is not checked", sections[:1], "open")


def _non_membership(claim: Claim, pool: Pool, view: TrustedView) -> Outcome:
    sid, _ = resolve(claim.subject, pool.ledger)
    require_entity(sid, view)
    cls = norm_class(claim.object)
    known = set(view.ontology.superclasses) | {c for s in view.ontology.superclasses.values() for c in s}
    if cls not in known and cls[4:] not in view.entity_class.values():
        raise _Reject("invalid_reference", f"{cls} is not a class in the ontology")
    if cls in view.types(sid):
        return Outcome("contradicted", f"the dataset types {sid} as {cls}", world="closed")
    listing = _listing(pool, sid, "rdf:type", "outgoing")
    if listing is not None and listing.content["complete"]:
        _check_listing(listing, view)
        return Outcome("supported", f"the complete class listing of {sid} does not include {cls}", [listing],
                       "closed")
    for kind in ("entity_record", "entity_mention"):
        hits, _ = pool.find(kind, lambda c: c["id"] == sid)
        if hits:
            stated = norm_class(hits[0].content["class"])
            if norm_class(f"med:{view.class_of(sid)}") != stated:
                raise _Reject("verification_error", f"{hits[0].evidence_id} gives {sid} another class than the dataset")
            return Outcome("supported", f"{sid} is a {stated}, and the ontology does not make a {stated} a {cls}",
                           hits[:1], "closed")
    return Outcome("insufficient_evidence", f"no tool in this request returned the class of {sid}")


def _name_not_found(claim: Claim, pool: Pool, view: TrustedView) -> Outcome:
    name = str(claim.subject or "").strip()
    if len(name) < 2:
        raise _Reject("invalid_reference", "the claim names nothing")
    labels = {i: norm_text(label) for i, label in view.labels().items()}
    exact = sorted(i for i, label in labels.items() if label == norm_text(name))
    if exact:
        return Outcome("contradicted", f"{', '.join(exact)} has this name", world="closed")
    queries = [norm_text(claim.object)] if claim.object else []
    misses, _ = pool.find("no_match", lambda c: c["scope"] == "entity names or titles" and len(norm_text(c["query"])) >= 2
                          and norm_text(c["query"]) in norm_text(name)
                          and (not queries or norm_text(c["query"]) in queries))
    if not misses:
        return Outcome("insufficient_evidence", f"no search in this request looked for a part of {name!r} and found nothing")
    query = norm_text(misses[0].content["query"])
    hit = sorted(i for i, label in labels.items() if query in label)
    if hit:
        raise _Reject("verification_error", f"the search reported no match for {query!r}, but {hit[0]} contains it")
    return Outcome("supported", f"no entity name or title contains {misses[0].content['query']!r}", misses[:1],
                   "closed")


def _sections_of(doc: str, view: TrustedView) -> list[str]:
    return [label for label, _ in split_sections((view.record(doc) or {}).get("body_text") or "")]


def _no_section(claim: Claim, pool: Pool, view: TrustedView) -> Outcome:
    sid, _ = resolve(claim.subject, pool.ledger)
    require_entity(sid, view)
    matches = [s for s in SECTION_LABELS if s.casefold() == (claim.predicate or "").strip().casefold()]
    if not matches:
        raise _Reject("invalid_reference", f"{claim.predicate!r} is not a section of an article or procedure")
    section = matches[0]
    used: list[Evidence] = []
    if view.class_of(sid) in DOCUMENT_CLASSES:
        docs = [sid]
    else:
        docs = []
        for predicate in ("med:documents", "med:appliesTo"):
            listing = _listing(pool, sid, predicate, "incoming")
            if listing is None or not listing.content["complete"]:
                return Outcome("insufficient_evidence", f"no complete incoming {predicate} listing for {sid} in this "
                               "request, so other documents cannot be ruled out", world="open")
            _check_listing(listing, view)
            used.append(listing)
            docs += listing.content["items"]
    for doc in sorted(set(docs)):
        outlines, _ = pool.find("document_outline", lambda c: c["doc"] == doc)
        if not outlines:
            return Outcome("insufficient_evidence", f"no tool in this request returned the outline of {doc}",
                           used, "open")
        if outlines[0].content["sections"] != _sections_of(doc, view):
            raise _Reject("verification_error", f"outline {outlines[0].evidence_id} disagrees with the dataset for {doc}")
        if section in outlines[0].content["sections"]:
            return Outcome("contradicted", f"{doc} has a {section} section", used + outlines[:1], "closed")
        used.append(outlines[0])
    where = f"{len(set(docs))} document(s) checked" if docs else "no document documents or applies to it"
    return Outcome("supported", f"no {section} section for {sid}: {where}", used, "closed")


RULES = {
    "existence": _existence,
    "nonexistence": _nonexistence,
    "classification": _classification,
    "attribute": _attribute,
    "relationship": _relationship,
    "no_relationship": _no_relationship,
    "collection": _collection,
    "count": _count,
    "quotation": _quotation,
    "non_membership": _non_membership,
    "name_not_found": _name_not_found,
    "no_section": _no_section,
}
assert set(RULES) == set(IMPLEMENTED_CLAIM_TYPES)


# --- entry points ------------------------------------------------------------------


CITATION_POLICIES = ("strict", "repair")


def verify_claim(claim: Claim, ledger: EvidenceLedger, view: TrustedView,
                 citation_policy: str = "strict") -> ClaimResult:
    """One status for one claim.

    ``citation_policy``: "strict" (default) rejects a supported claim whose
    citations do not support it. "repair" (ADR 0008, off by default) replaces
    such a citation with the evidence the rule used, only when every cited ID
    exists in this request's ledger as ordinary evidence (no invented ID, no
    not-found or no-match item, same dataset): the claim itself is never
    changed, and the original citation is kept in ``citation_repair``.
    """
    def result(status: str, reason: str, outcome: Outcome | None = None, cited: bool = False) -> ClaimResult:
        used = [e.evidence_id for e in (outcome.used if outcome else [])]
        provenance = "none"
        if used:
            provenance = "cited" if set(used) <= set(claim.evidence_refs) else "resolved_by_verifier"
        return ClaimResult(claim=claim, status=status, reason=reason, evidence_used=used,
                           evidence_provenance=provenance, world=outcome.world if outcome else None,
                           proof=outcome.proof if outcome else None)

    ctype = claim.claim_type
    if ctype == "malformed":
        return result("verification_error", f"the claim could not be read: {claim.object}")
    if ctype in KNOWN_UNSUPPORTED_CLAIM_TYPES or ctype not in RULES:
        return result("unsupported_claim_type", f"claims of type {ctype!r} are not checked deterministically"
                      + (f". {F15_NOTE}" if ctype == "document_change" else ""))
    if claim.dataset_identity and view.fingerprint and claim.dataset_identity != view.fingerprint:
        return result("stale_evidence", "the claim is bound to another dataset than the one verified")
    for ref in claim.evidence_refs:
        ev = ledger.get(ref)
        if ev is None:
            return result("invalid_reference", f"cites {ref}, which no tool returned in this request")
        if ev.dataset_fingerprint != view.fingerprint:
            return result("stale_evidence", f"{ref} comes from another dataset than the one verified")
        if ev.evidence_type == "absence" and ctype != "nonexistence":
            return result("invalid_reference", f"{ref} is a not-found result, which is not evidence for this claim")
        if ev.evidence_type == "no_match" and ctype != "name_not_found":
            return result("invalid_reference", f"{ref} is a search that found nothing, which is not evidence for this claim")
    try:
        outcome = RULES[ctype](claim, Pool(claim, ledger), view)
    except _Reject as r:
        return result(r.status, r.reason)
    except Exception as exc:  # noqa: BLE001 - a failed check is reported, never treated as support
        return result("verification_error", f"the check failed: {type(exc).__name__}")
    if outcome.status == "supported" and claim.evidence_refs and not _citation_supports(claim, outcome, ledger):
        cited = ", ".join(claim.evidence_refs)
        if citation_policy == "repair":
            # Every cited ID passed the checks above: it exists, is current, and is not an absence item.
            repaired = result(outcome.status, outcome.reason + f"; citation repaired: cited {cited}", outcome)
            repaired.citation_repair = {"original": list(claim.evidence_refs),
                                        "resolved": [e.evidence_id for e in outcome.used],
                                        "reason": "the cited items do not hold this fact; the verifier found the "
                                                  "items that do in this request's evidence"}
            repaired.evidence_provenance = "resolved_by_verifier"
            return repaired
        return result("invalid_reference", f"the cited evidence ({cited}) does not support this claim")
    return result(outcome.status, outcome.reason, outcome)


def _listing_holds(listing: Evidence, ev: Evidence) -> bool:
    """True when ``listing`` is the listing ``ev`` belongs to (or ``ev`` itself)."""
    if ev.evidence_id == listing.evidence_id:
        return True
    if ev.evidence_type != "fact":
        return False
    c, f = listing.content, ev.content
    if c["predicate"] != f["p"]:
        return False
    if c["direction"] == "outgoing":
        return c["subject"] == f["s"] and f["o"] in c["items"]
    return c["subject"] == f["o"] and f["s"] in c["items"]


def _citation_supports(claim: Claim, outcome: Outcome, ledger: EvidenceLedger) -> bool:
    """A claim that cites evidence must cite what supports it.

    Accepted: a cited item is one the rule used; a cited listing holds a fact
    the rule used (same tool call, same predicate and direction, the other end
    among its items); or a cited entity record comes from the same tool call
    and entity as an item the rule used. Citing an unrelated item (another
    fact, another listing from the same call, another entity's proof) is
    rejected even when the ledger holds support elsewhere: the citation itself
    would be false.
    """
    used = {e.evidence_id: e for e in outcome.used}
    for ref in claim.evidence_refs:
        if ref in used:
            return True
        cited = ledger.get(ref)
        if cited is None:
            continue
        for ev in used.values():
            if ev.tool_call_id != cited.tool_call_id:
                continue
            if cited.evidence_type == "listing" and _listing_holds(cited, ev):
                return True
            if cited.evidence_type == "entity_record" and ev.source_entity == cited.source_entity:
                return True
    return False


def verify_claims(claims: list[Claim], ledger: EvidenceLedger, view: TrustedView,
                  citation_policy: str = "strict") -> list[ClaimResult]:
    return [verify_claim(c, ledger, view, citation_policy) for c in claims]
