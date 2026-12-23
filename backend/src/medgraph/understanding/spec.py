"""QuestionSpec: what a question asks, kept apart from how it was worked out.

A spec has four parts (ADR 0008):

- ``requested``: what the text explicitly asks for, read by fixed patterns
  (intent, predicate, direction, answer shape, document sections);
- ``references``: what the text names, resolved against the verified dataset
  (``resolve.py``);
- ``model_interpretation``: filled only on the model-assisted path, with the
  tool calls the model chose. A model never writes ``requested`` or
  ``references``, so a model-generated ID never becomes a user reference;
- ``ambiguities``: what could not be settled, stated as text.

The patterns cover the question forms the deterministic routes answer. A
question none of them reads is left to the model-assisted path; the spec then
says ``intent: "open"``. This is not a general language parser.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from medgraph.understanding.compose import GraphQuery, read as read_graph_query
from medgraph.understanding.knowledge import KnowledgeIndex
from medgraph.understanding.resolve import Reference, Resolution, resolve

SPEC_VERSION = "question-spec/1"

Intent = Literal["lookup", "classification", "relationship", "count", "document", "versions", "out_of_scope",
                 "compose", "open"]
Shape = Literal["yes_no", "list", "count", "record", "explanation", "procedure", "versions", "none"]

OUT_OF_SCOPE_RE = re.compile(
    r"\b(clinical(?:ly)?|dos(?:e|es|age|ing)|heparin|anticoagulants?|drugs?|medications?|prescri\w*|"
    r"diagnos(?:is|e)|spo2|prices?|costs?|salar(?:y|ies)|staffing)\b"
    r"|\bpatient(?:'s|s'?)?\b(?!\s+(?:monitor|table))", re.IGNORECASE)

# Class words a classification question may use -> ontology class.
CLASS_WORDS = {
    "person": "Person", "equipment": "Equipment", "part": "Part", "product system": "ProductSystem",
    "system": "ProductSystem", "knowledge resource": "KnowledgeResource", "document": "KnowledgeResource",
    "knowledge article": "KnowledgeArticle", "article": "KnowledgeArticle", "service procedure": "ServiceProcedure",
    "procedure": "ServiceProcedure", "field service engineer": "FieldServiceEngineer",
    "engineer": "FieldServiceEngineer", "hospital site": "HospitalSite", "site": "HospitalSite",
    "hospital": "HospitalSite", "department": "Department", "organization unit": "OrganizationUnit",
    "organisation unit": "OrganizationUnit", "business entity": "BusinessEntity", "event": "Event",
    "incident": "Incident", "work order": "WorkOrder",
}

E = "@E"  # the resolved entity's place in the masked question
# (pattern, predicate, direction). Checked in order; the first match wins.
RELATION_PATTERNS: list[tuple[str, str, str]] = [
    (rf"\bdoes {E} (?:\w+ )?(?:depend|rely) (?:on|upon)\b", "med:dependsOn", "outgoing"),
    (rf"\b{E} (?:depends|relies) (?:on|upon) (?:what|which)\b", "med:dependsOn", "outgoing"),
    (rf"\bdoes {E} (?:need|require)\b", "med:dependsOn", "outgoing"),
    (rf"\bdependenc(?:y|ies) of {E}|\b{E}(?:'s)? dependencies\b", "med:dependsOn", "outgoing"),
    (rf"\b(?:depend|depends|rely|relies|dependent) (?:on|upon) {E}", "med:dependsOn", "incoming"),
    (rf"\b(?:needs?|requires?) {E}\b|\bdependents of {E}", "med:dependsOn", "incoming"),
    (rf"\b(?:what|which) (?:\w+ )*?(?:supersedes?|replaces?) {E}|\bis {E} (?:still )?(?:superseded|replaced)",
     "med:supersedes", "incoming"),
    (rf"\b(?:what|which) (?:\w+ )*?does {E} (?:supersede|replace)", "med:supersedes", "outgoing"),
    (rf"\b(?:what|which) (?:\w+ )*?(?:systems?|equipment) (?:is|are) {E} (?:a )?part of|\bis {E} (?:a )?part of"
     rf"|\b{E} (?:is |belongs? )?(?:a )?part of (?:what|which)", "med:partOf", "outgoing"),
    (rf"\bparts? (?:of|in|on) {E}|\b{E}(?:'s)? parts\b|\bdoes {E} (?:have|contain|include)\b"
     rf"|\bcomponents? of {E}|\bmake up {E}", "med:hasPart", "outgoing"),
    (rf"\b(?:articles?|documents?|documentation|knowledge articles?) (?:that |which )?(?:for|about|on|covers?|"
     rf"covering|documents?|documenting) {E}",
     "med:documents", "incoming"),
    (rf"\bwhat does {E} document\b", "med:documents", "outgoing"),
    (rf"\bprocedures? (?:that |which )?(?:for|on|appl(?:y|ies|ying) to) {E}", "med:appliesTo", "incoming"),
    (rf"\bwhat does {E} apply to\b", "med:appliesTo", "outgoing"),
    (rf"\bwhere is {E} (?:installed|located)|\bwhich site (?:is|has) {E}", "med:installedAt", "outgoing"),
    (rf"\b(?:systems?|equipment) (?:are |is )?(?:installed |located )?(?:at|in) {E}", "med:hostsSystem", "outgoing"),
    (rf"\bwho is {E} assigned to|\b{E} (?:is )?assigned to (?:whom|who)", "med:assignedTo", "outgoing"),
    (rf"\b(?:who|which engineers?) (?:works?|work) (?:in|for|at) {E}|\bengineers (?:in|of) {E}",
     "med:employs", "outgoing"),
    (rf"\b(?:which|what) department (?:employs|is) {E}|\bwho employs {E}", "med:employedBy", "outgoing"),
    (rf"\bincidents? (?:affecting|for|on|about) {E}|\bincidents? (?:\w+ )?(?:affect|affects|involve|involves) {E}",
     "med:affectedBy", "outgoing"),
    (rf"\bwhat does {E} affect\b", "med:affects", "outgoing"),
    (rf"\bwork orders? (?:for|addressing) {E}", "med:addressedBy", "outgoing"),
]
TWO_HOP_RE = re.compile(r"\b(?:articles?|documents?|documentation|procedures?|incidents?|work orders?)\b"
                        r".*\bparts?\b", re.IGNORECASE)
LOOKUP_RE = re.compile(rf"^(?:please )?(?:tell me about|look up|lookup|show(?: me)?|describe|details (?:of|for|on)|"
                       rf"what is|what's|who is|where is|find) (?:the )?{E}\b|^{E}\??$", re.IGNORECASE)
CLASSIFICATION_RE = re.compile(rf"^(?:is|are) {E} (?:a|an) (?P<cls>[a-z ]+?)\??$", re.IGNORECASE)

WHY_RE = re.compile(r"\bwhy\b|\bcaus(?:e|es|ed|ing)\b|\broot cause\b|\breason\b", re.IGNORECASE)
HOW_RE = re.compile(r"\bhow (?:do|can|should|to)\b|\bfix\b|\brepair\b|\breplace\b|\bswap\b|"
                    r"\bwhat (?:should|do|can) (?:i|we) do\b|\bwhat now\b|\bwhat to do\b|\bresol(?:ve|ution)\b",
                    re.IGNORECASE)
CHECK_RE = re.compile(r"\bchecks?\b|\bchecklist\b|\binspect\w*\b|\btroubleshoot\w*\b", re.IGNORECASE)
VERSION_RE = re.compile(r"\bstill\b|\binterim\b|\bworkaround\b|\bsuperseded\b|\boutdated\b"
                        r"|\b(?:current|latest|newest|most recent)\b(?:\s+\S+){0,5}?\s+(?:version|revision|article|guide|"
                        r"guidance)\b|\bolder (?:one|article|revision|version)\b", re.IGNORECASE)


class Requested(BaseModel):
    """What the question text asks for, read by fixed patterns."""

    intent: Intent
    shape: Shape = "none"
    predicate: str | None = None
    direction: Literal["outgoing", "incoming"] | None = None
    target_class: str | None = None
    sections: list[str] = Field(default_factory=list)  # document sections the answer needs
    subject_ref: int | None = None  # index into references of the entity asked about
    pattern: str | None = None  # which rule read it (for traces and evaluation)
    query: GraphQuery | None = None  # intent "compose": the typed graph query (compose.py)


class QuestionSpec(BaseModel):
    version: str = SPEC_VERSION
    text: str
    requested: Requested
    references: list[Reference]
    ambiguities: list[str] = Field(default_factory=list)
    model_interpretation: list[dict[str, Any]] = Field(default_factory=list)

    @property
    def subject(self) -> Reference | None:
        i = self.requested.subject_ref
        return None if i is None else self.references[i]

    def mentioned_ids(self) -> set[str]:
        """IDs the user's text named or that resolved from it (never a model's choice)."""
        out = {r.entity_id for r in self.references if r.entity_id}
        for r in self.references:
            out |= set(r.candidates)
        return out

    def public(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude={"model_interpretation"} if not self.model_interpretation
                               else set())


def _masked(text: str, ref: Reference) -> str:
    if ref.span is None:
        return text
    return text[: ref.span[0]] + E + text[ref.span[1]:]


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().rstrip("?.! ")).strip()


def _sections(text: str) -> list[str]:
    out: list[str] = []
    if WHY_RE.search(text):
        out.append("Likely cause")
    if HOW_RE.search(text):
        out += ["Resolution", "Checks"]
    elif CHECK_RE.search(text):
        out.append("Checks")
    return out


def understand(question: str, index: KnowledgeIndex, resolution: Resolution | None = None) -> QuestionSpec:
    res = resolution or resolve(question, index)
    refs = res.references
    text = _clean(question)
    spec = QuestionSpec(text=question, requested=Requested(intent="open"), references=refs)
    ambiguous = [r for r in refs if r.status == "ambiguous"]
    for r in ambiguous:
        spec.ambiguities.append(f"'{r.text}' matches {len(r.candidates)} entities: {', '.join(r.candidates)}")
    for r in refs:
        if r.status in ("not_found", "unresolved") and r.note:
            spec.ambiguities.append(f"'{r.text}': {r.note}")

    if OUT_OF_SCOPE_RE.search(question):
        spec.requested = Requested(intent="out_of_scope", pattern="out_of_scope_terms")
        return spec

    # Two-hop walks and comparisons over resolved references (Mission 05): a typed graph query.
    graph_query = read_graph_query(question, refs, index)
    if graph_query is not None:
        first = next(i for i, r in enumerate(refs) if r.entity_id == graph_query.subjects[0])
        spec.requested = Requested(intent="compose", shape="list", subject_ref=first, pattern=graph_query.pattern,
                                   query=graph_query)
        return spec

    # Forms about one named entity (an ID, or a system or site named in full).
    named = [i for i, r in enumerate(refs) if r.span is not None and r.kind in ("id", "system", "site", "name")]
    if len(named) == 1:
        i = named[0]
        masked = _clean(_masked(question, refs[i]))
        m = CLASSIFICATION_RE.match(masked)
        if m:
            cls = CLASS_WORDS.get(re.sub(r"\s+", " ", m.group("cls").strip().casefold()))
            spec.requested = Requested(intent="classification", shape="yes_no", target_class=cls, subject_ref=i,
                                       pattern="is_a")
            if cls is None:
                spec.ambiguities.append(f"'{m.group('cls')}' is not a class in the ontology")
            return spec
        count = bool(re.match(r"^how many\b", masked, re.IGNORECASE))
        for pattern, predicate, direction in RELATION_PATTERNS:
            if predicate == "med:hasPart" and TWO_HOP_RE.search(masked):
                continue  # "articles about the parts of E" asks about the parts' documents: two hops, not routed
            if re.search(pattern, masked, re.IGNORECASE):
                spec.requested = Requested(intent="count" if count else "relationship",
                                           shape="count" if count else "list", predicate=predicate,
                                           direction=direction, subject_ref=i, pattern=pattern)
                return spec
        if LOOKUP_RE.match(masked):
            spec.requested = Requested(intent="lookup", shape="record", subject_ref=i, pattern="lookup")
            return spec

    # Equipment problems and how-to questions: answered from documents.
    sections = _sections(question)
    equipment = [i for i, r in enumerate(refs) if r.kind in ("part", "system")]
    if VERSION_RE.search(question) and equipment:
        spec.requested = Requested(intent="versions", shape="versions", sections=sections,
                                   subject_ref=_best_equipment(refs), pattern="versions")
        return spec
    if sections and (equipment or not named):
        spec.requested = Requested(intent="document",
                                   shape="explanation" if "Likely cause" in sections else "procedure",
                                   sections=sections, subject_ref=_best_equipment(refs), pattern="document")
        return spec
    return spec


def _best_equipment(refs: list[Reference]) -> int | None:
    """The part if one was named, else the system."""
    for kind in ("part", "system"):
        for i, r in enumerate(refs):
            if r.kind == kind:
                return i
    return None
