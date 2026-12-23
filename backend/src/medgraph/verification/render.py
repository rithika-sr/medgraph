"""Templates for verified claims, and the response policies.

The answer text is built only from claims the verifier marked ``supported``,
each rendered by a fixed template from dataset values (IDs, labels, section
text). The model's own wording is never shown as an answer. Claims that were
not supported are listed in ``claims`` with their status and reason, and
summarised in ``limitations``; they do not appear in ``answer``.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Callable

from medgraph.verification.contracts import (
    AgentResponse,
    Citation,
    Claim,
    ClaimResult,
    VerificationSummary,
)
from medgraph.verification.ledger import EvidenceLedger, summarize
from medgraph.verification.plan import AnswerPlan
from medgraph.verification.trusted import TrustedView
from medgraph.verification.verifier import (
    F15_NOTE,
    VERIFIER_VERSION,
    norm_class,
    norm_predicate,
    resolve,
    verify_claim,
)

DONT_KNOW = "I don't know."

PHRASES = {
    "med:dependsOn": "depends on",
    "med:partOf": "is part of",
    "med:hasPart": "has part",
    "med:supersedes": "supersedes",
    "med:documents": "documents",
    "med:appliesTo": "applies to",
    "med:installedAt": "is installed at",
    "med:hostsSystem": "hosts",
    "med:assignedTo": "is assigned to",
    "med:hasAssignee": "has assignee",
    "med:addresses": "addresses",
    "med:addressedBy": "is addressed by",
    "med:affects": "affects",
    "med:affectedBy": "is affected by",
    "med:employedBy": "is employed by",
    "med:employs": "employs",
}
RULE_NAMES = {"R1": "R1, transitive", "R2": "R2, inverse", "R3": "R3, subclass"}


def name(entity_id: str, view: TrustedView) -> str:
    label = view.label(entity_id)
    return f"{label} ({entity_id})" if label and label != entity_id else entity_id


def _proof_text(proof: dict[str, Any] | None) -> str:
    if not proof:
        return ""
    premises = "; ".join(" ".join(p) for p in proof["premises"])
    return f" Inferred by rule {RULE_NAMES.get(proof['rule'], proof['rule'])} from: {premises}."


def render_claim(result: ClaimResult, view: TrustedView, ledger: EvidenceLedger) -> str:
    """Template text for one supported claim. Labels are rendered as the IDs they resolved to."""
    c: Claim = result.claim
    t = c.claim_type
    sid = c.subject.strip() if t in ("nonexistence", "name_not_found") else resolve(c.subject, ledger)[0]
    if t == "existence":
        return f"{name(sid, view)} is a {view.class_of(sid)} in the dataset."
    if t == "nonexistence":
        return f"{c.subject} was not found in the dataset."
    if t == "name_not_found":
        searched = f' (no name or title contains "{c.object}")' if c.object else ""
        return f'No entity in the dataset is named "{c.subject}"{searched}.'
    if t == "non_membership":
        return f"{name(sid, view)} is not a {norm_class(c.object)[4:]}."
    if t == "no_section":
        section = c.predicate
        if view.class_of(sid) in ("KnowledgeArticle", "ServiceProcedure"):
            return f'{name(sid, view)} has no "{section}" section.'
        docs = sorted({i for i in (view.listing(sid, "med:documents", "incoming")
                                   | view.listing(sid, "med:appliesTo", "incoming"))})
        checked = f" (checked: {', '.join(docs)})" if docs else " (no article or procedure covers it)"
        return f'No article or procedure for {name(sid, view)} has a "{section}" section{checked}.'

    if t == "classification" or (t == "relationship" and norm_predicate(c.predicate) == "rdf:type"):
        cls = norm_class(c.object)[4:]
        return f"{name(sid, view)} is a {cls}." + _proof_text(result.proof)
    if t == "attribute":
        return f"{name(sid, view)} has {c.predicate.replace('_', ' ')} {c.object}."
    if t == "relationship":
        oid = resolve(c.object, ledger)[0]
        phrase = PHRASES.get(norm_predicate(c.predicate), norm_predicate(c.predicate))
        return f"{name(sid, view)} {phrase} {name(oid, view)}." + _proof_text(result.proof)
    predicate = norm_predicate(c.predicate)
    phrase = PHRASES.get(predicate, predicate)
    if t == "no_relationship":
        if c.direction == "outgoing":
            return f"The dataset has no facts of the form: {sid} {phrase} another entity."
        return f"The dataset has no facts of the form: another entity {phrase} {sid}."
    if t == "collection":
        items = c.object if isinstance(c.object, list) else [c.object]
        listed = ", ".join(name(resolve(i, ledger)[0], view) for i in items)
        lead = "The complete list" if c.scope == "complete" else "Including"
        if c.direction == "outgoing":
            return f"{lead}: {name(sid, view)} {phrase} {listed}."
        if len(items) == 1:
            return f"{lead}: {listed} {phrase} {name(sid, view)}."
        what = "complete list" if c.scope == "complete" else "list includes"
        return (f"The {what} of entities with the fact \"<entity> {phrase} {name(sid, view)}\": {listed}."
                if c.scope == "complete" else
                f"Including these entities with the fact \"<entity> {phrase} {name(sid, view)}\": {listed}.")
    if t == "count":
        qualifier = "at least " if c.scope == "at_least" else "exactly "
        n = int(c.object)
        if c.direction == "outgoing":
            return f"Number of facts \"{name(sid, view)} {phrase} <entity>\": {qualifier}{n}."
        return f"Number of facts \"<entity> {phrase} {name(sid, view)}\": {qualifier}{n}."
    if t == "quotation":
        section = c.predicate or "text"
        text = f'{name(sid, view)}, section "{section}", says: "{str(c.object).strip()}"'
        if (c.predicate or "").casefold() == "revision note":
            text += " " + F15_NOTE
        return text
    return ""


def _citations(results: list[ClaimResult], ledger: EvidenceLedger) -> list[Citation]:
    seen: dict[str, Citation] = {}
    for r in results:
        if r.status != "supported":
            continue
        for eid in r.evidence_used:
            ev = ledger.get(eid)
            if ev and eid not in seen:
                seen[eid] = Citation(evidence_id=eid, evidence_type=ev.evidence_type, source_entity=ev.source_entity,
                                     summary=summarize(ev), tool=ev.tool, tool_call_id=ev.tool_call_id,
                                     location=ev.location)
    return list(seen.values())


def _summary(results: list[ClaimResult]) -> VerificationSummary:
    counts = Counter(r.status for r in results)
    supported = counts.get("supported", 0)
    return VerificationSummary(proposed=len(results), supported=supported, withheld=len(results) - supported,
                               by_status=dict(sorted(counts.items())), verifier=VERIFIER_VERSION)


def _withheld_note(r: ClaimResult) -> str:
    c = r.claim
    return f"Withheld {c.claim_type} claim {c.claim_id} about {c.subject or 'nothing'}: {r.status} ({r.reason})."


def _f15_once(text: str) -> str:
    """Show the F-15 notice once, after the last revision note it qualifies."""
    if text.count(F15_NOTE) <= 1:
        return text
    head, _, tail = text.rpartition(F15_NOTE)
    return re.sub(r"\s+", " ", head.replace(F15_NOTE, "") + F15_NOTE + tail).strip()


def respond(plan: AnswerPlan | None, ledger: EvidenceLedger, view: TrustedView, *, trace: list[dict],
            steps: int, failure: str | None = None,
            failure_status: str = "verification_failed", prefix: str = "",
            gaps: list[str] | None = None,
            relevance: Callable[[list[ClaimResult]], dict[str, Any]] | None = None,
            citation_policy: str = "strict") -> AgentResponse:
    """Verify the plan's claims and apply the response policy.

    ``prefix`` (a deterministic route's "Yes." or "No.") is shown before the
    supported claims only when every claim is supported. ``gaps`` are fixed
    statements of what the answer does not cover; with them, an answer whose
    claims are all supported is ``partially_answered``. ``relevance`` judges
    the supported claims against the question (understanding/relevance.py):
    a claim it marks off-question stays in ``claims`` but is not shown.
    """
    identity = view.identity or None
    base_limits = [
        f"Checked against tool results from this request and dataset {view.version} "
        f"({(view.fingerprint or 'unknown')[:12]}) by {VERIFIER_VERSION}.",
        "Document content is checked as exact quotation only; paraphrase is not verified.",
    ]

    def build(status: str, answer: str, results: list[ClaimResult], limits: list[str]) -> AgentResponse:
        return AgentResponse(
            response_status=status, answer=answer, claims=results, citations=_citations(results, ledger),
            verification_summary=_summary(results), limitations=limits + base_limits,
            dataset_identity=identity, trace=trace, steps=steps, grounded=True,
        )

    if plan is None:
        return build(failure_status, f"{DONT_KNOW} {failure or 'The answer could not be checked, so it is not shown.'}",
                     [], [])
    if plan.kind == "not_found" and not plan.claims and plan.subject:
        plan.claims = [Claim(claim_id="C1", claim_type="nonexistence", subject=plan.subject,
                             dataset_identity=view.fingerprint)]
    if plan.kind == "clarify":
        options = [Claim(claim_id=f"O{i + 1}", claim_type="existence", subject=o, dataset_identity=view.fingerprint)
                   for i, o in enumerate(plan.options)]
        results = [verify_claim(c, ledger, view) for c in options]
        ok = [r for r in results if r.status == "supported"]
        if len(ok) >= 2:
            listed = " or ".join(name(r.claim.subject, view) for r in ok)
            return build("clarification_needed", f"More than one entity matches. Which one do you mean: {listed}?",
                         results, [])
        return build("insufficient_evidence",
                     f"{DONT_KNOW} The question may refer to more than one entity, but the options could not be verified.",
                     results, [_withheld_note(r) for r in results if r.status != "supported"])
    if plan.kind == "out_of_scope" and not plan.claims:
        return build("out_of_scope", "This question is outside what the MedGraph dataset covers, so it is not answered.",
                     [], [])

    results = [verify_claim(c, ledger, view, citation_policy) for c in plan.claims]
    supported = [r for r in results if r.status == "supported"]
    for r in supported:
        r.rendered = render_claim(r, view, ledger)
    withheld = [_withheld_note(r) for r in results if r.status != "supported"]
    judged = relevance(results) if relevance else None
    off = set(judged["off_question"]) if judged else set()
    if off:
        withheld += [f"Not shown: claim {r.claim.claim_id} is verified but does not address the question "
                     f"({judged['claims'][r.claim.claim_id]['reason']})." for r in supported if r.claim.claim_id in off]
        if not [r for r in supported if r.claim.claim_id not in off]:
            out = build("insufficient_evidence", f"{DONT_KNOW} The verified statements do not answer the question "
                        "asked, so they are not shown.", results, withheld)
            out.relevance = judged
            return out
        results_shown = [r for r in supported if r.claim.claim_id not in off]
        out = build("partially_answered", " ".join(r.rendered for r in results_shown)
                    + " Some statements were not shown.", results, withheld)
        out.relevance = judged
        return out
    if not plan.claims:
        return build("insufficient_evidence", f"{DONT_KNOW} The tools returned no information that answers this.", [], [])
    if not supported:
        return build("insufficient_evidence",
                     f"{DONT_KNOW} No statement in the draft answer could be verified, so none is shown.",
                     results, withheld)
    text = " ".join(r.rendered for r in supported)
    if all(r.claim.claim_type in ("nonexistence", "name_not_found") for r in supported) \
            and len(supported) == len(results):
        return build("not_found", f"{DONT_KNOW} {text}", results, [])
    if len(supported) == len(results):
        if gaps:
            return build("partially_answered", prefix + _f15_once(text), results, list(gaps))
        return build("answered", prefix + _f15_once(text), results, [])
    return build("partially_answered",
                 f"{text} Some statements could not be verified and are not shown.", results, withheld)
