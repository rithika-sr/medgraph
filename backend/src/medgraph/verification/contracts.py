"""Typed contracts for claims, evidence, verification results and agent responses.

Every value here is plain data: no rdflib terms, so the same contracts serve the
API, the recorded runs and the evaluation harness. Entity references are plain
dataset IDs (``PART-0004``), classes and predicates are CURIEs (``med:Part``,
``med:dependsOn``).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# --- Claim types -------------------------------------------------------------------

# Implemented: each is checked by a deterministic rule in verifier.py.
IMPLEMENTED_CLAIM_TYPES: tuple[str, ...] = (
    "existence",        # entity X exists in the dataset
    "nonexistence",     # entity X does not exist in the dataset (closed world over IDs)
    "classification",   # X rdf:type C (stated or inferred by R3)
    "attribute",        # X.field = value
    "relationship",     # S predicate O (stated, inferred by R1/R2, or either)
    "no_relationship",  # S has no predicate facts in a direction (closed world over facts)
    "collection",       # the items S predicate X: a subset of them, or the complete list
    "count",            # how many S predicate X: exact, or a lower bound
    "quotation",        # document D, section Sec, contains this exact text
    # Added in Mission 05A (ADR 0008) for the deterministic routes; each is closed-world.
    "non_membership",   # X is not of class C (complete class listing, or the ontology hierarchy)
    "name_not_found",   # no entity name or title contains the searched text (closed world over labels)
    "no_section",       # no document about X (or document X itself) has section Sec
)

# Named so that a model proposing them gets a clear, typed refusal rather than a
# parse error. None can be checked deterministically from the dataset.
KNOWN_UNSUPPORTED_CLAIM_TYPES: tuple[str, ...] = (
    "paraphrase",       # a restatement of document content: entailment is not deterministic
    "causal",           # X causes Y: the dataset has dependencies, not causes
    "document_change",  # "revision 2 adds a check": a revision note is not proof of the change (F-15)
    "recommendation",   # advice, next steps
    "temporal",         # orderings or dates not stored as attributes
)

# Brief category -> implemented claim type(s). Kept here so docs and tests agree.
BRIEF_CATEGORY_MAP: dict[str, str] = {
    "entity existence": "existence / nonexistence",
    "entity classification": "classification",
    "entity attribute": "attribute",
    "stated relationship": "relationship (basis=stated)",
    "inferred relationship": "relationship (basis=inferred)",
    "article applicability": "relationship med:documents",
    "procedure applicability": "relationship med:appliesTo",
    "article version or supersession": "relationship med:supersedes, attribute publishedOn",
    "collection membership or completeness": "collection (scope=subset|complete)",
    "aggregate or count": "count (scope=exact|at_least)",
    "document content": "quotation (exact text only); paraphrase is unsupported",
}

Basis = Literal["stated", "inferred", "any"]
Direction = Literal["outgoing", "incoming"]
Scope = Literal["subset", "complete", "exact", "at_least"]


class Claim(BaseModel):
    """One atomic statement the model wants to make.

    Field use by claim type:
    - existence / nonexistence: subject.
    - classification: subject, object = class CURIE, basis.
    - attribute: subject, predicate = attribute name, object = value.
    - relationship: subject, predicate, object, basis.
    - no_relationship: subject, predicate, direction.
    - collection: subject, predicate, direction, object = list of IDs, scope subset|complete.
    - count: subject, predicate, direction, object = integer, scope exact|at_least.
    - quotation: subject = document ID, predicate = section name or None, object = exact text.
    - non_membership: subject, object = class CURIE.
    - name_not_found: subject = the name as the user wrote it, object = the text searched for.
    - no_section: subject = equipment or document ID, predicate = section name.
    """

    model_config = ConfigDict(extra="forbid")

    claim_id: str
    claim_type: str
    subject: str
    predicate: str | None = None
    object: Any = None
    basis: Basis = "any"
    direction: Direction = "outgoing"
    scope: Scope | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    dataset_identity: str | None = None  # dataset fingerprint the claim is bound to


# --- Evidence -----------------------------------------------------------------------

EvidenceType = Literal[
    "fact",              # one triple, asserted or inferred (with its proof)
    "listing",           # all S predicate X in one direction, as one tool returned them
    "entity_record",     # an entity's record fields as a tool returned them
    "entity_mention",    # an ID, class and label from a search or list result
    "document_section",  # one labelled section of an article or procedure body
    "absence",           # a tool reported that an entity was not found
    "document_outline",  # the section labels one article or procedure has
    "no_match",          # a search that matched nothing: content {"query", "scope"}
]


class Evidence(BaseModel):
    """One item of evidence from a tool result in this request.

    ``absence`` items record a not-found result. They can support only a
    nonexistence claim; for every other claim type they are not evidence.
    ``no_match`` items record a search that found nothing. They can support
    only a name_not_found claim.
    Tool errors never produce evidence.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    evidence_id: str
    evidence_type: EvidenceType
    source_entity: str
    content: dict[str, Any]
    dataset_version: str | None
    dataset_fingerprint: str | None
    fingerprint: str  # sha256 of the canonical JSON of content
    tool_call_id: str
    tool: str
    location: str  # where in the tool result the item came from
    provenance: Literal["tool_result"] = "tool_result"


# --- Verification results -----------------------------------------------------------

Status = Literal[
    "supported",               # evidence from this request entails the claim, and the dataset agrees
    "contradicted",            # retrieved evidence and the dataset show the claim is false
    "insufficient_evidence",   # not shown either way by what was retrieved; not necessarily false
    "invalid_reference",       # cites evidence that does not exist or cannot support it, or names no entity
    "ambiguous",               # a reference matches more than one entity
    "stale_evidence",          # evidence or claim bound to another dataset identity
    "unsupported_claim_type",  # the claim type cannot be checked deterministically
    "verification_error",      # the check itself failed; never treated as support
]
STATUSES: tuple[str, ...] = Status.__args__  # type: ignore[attr-defined]

World = Literal["closed", "open"]


class ClaimResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim: Claim
    status: Status
    reason: str
    evidence_used: list[str] = Field(default_factory=list)
    # cited: the model named the evidence; resolved_by_verifier: the verifier found it in the ledger.
    evidence_provenance: Literal["cited", "resolved_by_verifier", "none"] = "none"
    world: World | None = None  # closed: decided by a complete listing or the ID index
    proof: dict[str, Any] | None = None  # for inferred facts: rule, premises, axioms
    rendered: str | None = None  # template text, only for supported claims
    # Set only under the "repair" citation policy (ADR 0008): the claim was supported by this
    # request's evidence but cited other items. {"original": [...], "resolved": [...], "reason": ...}.
    citation_repair: dict[str, Any] | None = None


# --- Agent response -----------------------------------------------------------------

ResponseStatus = Literal[
    "answered",              # every proposed claim is supported
    "partially_answered",    # some supported, some withheld
    "not_found",             # the entity asked about does not exist (verified)
    "insufficient_evidence", # the model abstained, or no claim could be supported
    "clarification_needed",  # more than one entity fits; options are verified to exist
    "out_of_scope",          # the question is outside the dataset
    "verification_failed",   # the answer could not be parsed or checked
]


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    evidence_type: EvidenceType
    source_entity: str
    summary: str
    tool: str
    tool_call_id: str
    location: str


class VerificationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposed: int
    supported: int
    withheld: int
    by_status: dict[str, int]
    verifier: str  # version label of the rules


class AgentResponse(BaseModel):
    """What /agent returns. ``grounded`` is the legacy ID-only check, kept for
    compatibility: it is NOT a statement that the answer is correct."""

    model_config = ConfigDict(extra="forbid")

    response_status: ResponseStatus
    answer: str
    claims: list[ClaimResult]
    citations: list[Citation]
    verification_summary: VerificationSummary
    limitations: list[str]
    dataset_identity: dict[str, Any] | None
    trace: list[dict[str, Any]]
    steps: int
    grounded: bool
    # Mission 05A (agent-response/3). Optional, so agent-response/2 records still validate.
    route: dict[str, Any] | None = None         # how the answer was produced: deterministic route or model-assisted
    question: dict[str, Any] | None = None      # the QuestionSpec: requested, resolved references, ambiguities
    relevance: dict[str, Any] | None = None     # structural relevance of each supported claim
    completeness: dict[str, Any] | None = None  # what was asked, what was answered, what is missing and why
    execution: dict[str, Any] | None = None     # timings and counts for this request
