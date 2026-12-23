"""Compositional graph queries: a typed, validated plan read from the question (Mission 05).

Three operations, each a bounded walk over relations the read-only tools
already serve. The plan is data, not code: the router executes it with
``get_relationship`` and ``get_entity`` calls, so every step is in the
evidence ledger and every claim goes through the verifier.

- ``traverse``: from one subject, follow ``hasPart`` (outgoing), then from
  each part one relation to the things the question names (articles via
  ``documents`` incoming, procedures via ``appliesTo`` incoming, incidents
  via ``affectedBy`` outgoing). At most ``MAX_INTERMEDIATE`` parts.
- ``compare_relations``: the same relation (``hasPart`` or ``dependsOn``,
  outgoing) for two subjects, side by side, with counts.
- ``compare_attribute``: one attribute of two records. An order between
  values is stated only for attributes in ``ORDERED_ATTRIBUTES``; the
  ontology defines none (criticality and severity are plain strings), so
  "is A more critical than B" is answered with both values and a stated gap,
  never with a ranking.

The patterns read a few phrasings of each form; anything else stays with the
model-assisted path. A model never writes a plan.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from medgraph.understanding.knowledge import KnowledgeIndex
from medgraph.understanding.resolve import Reference

QUERY_VERSION = "graph-query/1"
MAX_INTERMEDIATE = 20
# Attributes whose values have an order established by the domain contract (ontology). None does today.
ORDERED_ATTRIBUTES: dict[str, tuple[str, ...]] = {}
COMPARABLE = {"critical": ("Part", "criticality"), "severe": ("Incident", "severity")}
SECOND_HOP = {  # noun the question asks for -> (predicate, direction from the part, class of the far end)
    "article": [("med:documents", "incoming", "KnowledgeArticle")],
    "procedure": [("med:appliesTo", "incoming", "ServiceProcedure")],
    "document": [("med:documents", "incoming", "KnowledgeArticle"),
                 ("med:appliesTo", "incoming", "ServiceProcedure")],
    "incident": [("med:affectedBy", "outgoing", "Incident")],
}
FIRST_HOP = {"part": "med:hasPart", "component": "med:hasPart", "dependenc": "med:dependsOn"}

Predicate = Literal["med:hasPart", "med:dependsOn", "med:documents", "med:appliesTo", "med:affectedBy"]


class Hop(BaseModel):
    predicate: Predicate
    direction: Literal["outgoing", "incoming"]
    target_class: str | None = None


class GraphQuery(BaseModel):
    version: str = QUERY_VERSION
    operation: Literal["traverse", "compare_relations", "compare_attribute"]
    subjects: list[str] = Field(min_length=1, max_length=2)
    first: Hop | None = None
    second: list[Hop] = Field(default_factory=list, max_length=2)
    attribute: str | None = None
    max_intermediate: int = Field(default=MAX_INTERMEDIATE, ge=1, le=MAX_INTERMEDIATE)
    pattern: str

    @model_validator(mode="after")
    def _shape(self) -> "GraphQuery":
        if self.operation == "traverse":
            ok = len(self.subjects) == 1 and self.first is not None and bool(self.second) and self.attribute is None
        elif self.operation == "compare_relations":
            ok = len(self.subjects) == 2 and self.first is not None and not self.second and self.attribute is None
        else:
            ok = len(self.subjects) == 2 and self.first is None and not self.second and self.attribute is not None
        if not ok:
            raise ValueError(f"malformed {self.operation} query")
        if len(set(self.subjects)) != len(self.subjects):
            raise ValueError("a comparison needs two different subjects")
        return self


NOUNS = r"(?P<noun>knowledge articles?|articles?|service procedures?|procedures?|documents?|documentation|incidents?)"
TRAVERSE_RE = re.compile(rf"\b{NOUNS}\b(?:\s+\w+){{0,3}}?\s+(?:the\s+)?(?:parts?|components?)\s+(?:of|in|on)\s+"
                         rf"(?:the\s+)?@1\b", re.IGNORECASE)
COMPARE_REL_RE = re.compile(r"\b(?:compare|comparison of|difference between|differences between)\s+(?:the\s+)?"
                            r"(?P<noun>parts?|components?|dependencies)\s+of\s+(?:the\s+)?@1\s+(?:and|with|to|vs\.?)"
                            r"\s+(?:the\s+)?@2\b", re.IGNORECASE)
COMPARE_ATTR_RE = re.compile(r"\b(?:is|are|was)\s+(?:the\s+)?@1\s+(?:more|less)\s+(?P<adj>critical|severe)\s+than"
                             r"\s+(?:the\s+)?@2\b|\bwhich\s+(?:\w+\s+)?is\s+(?:more|less)\s+(?P<adj2>critical|severe)"
                             r"\b.*@1.*@2|@1\s+(?:and|or)\s+(?:the\s+)?@2\s*,?\s*which\s+(?:\w+\s+)?is\s+(?:the\s+)?"
                             r"(?:more|less)\s+(?P<adj3>critical|severe)\b", re.IGNORECASE)


def _noun(word: str) -> str:
    w = word.casefold()
    for key in ("article", "procedure", "incident"):
        if key in w:
            return key
    return "document"


def _masked(text: str, refs: list[Reference]) -> str:
    """The question with the first two resolved references replaced by @1 and @2 (in text order)."""
    out = text
    for n, r in sorted(enumerate(refs, start=1), key=lambda x: -(x[1].span or (0, 0))[0]):
        if r.span is not None:
            out = out[: r.span[0]] + f"@{n}" + out[r.span[1]:]
    return out


def read(question: str, references: list[Reference], index: KnowledgeIndex) -> GraphQuery | None:
    """A graph query when the question has one of the supported forms over resolved references; else None."""
    resolved = [r for r in references if r.status == "resolved" and r.entity_id and r.span is not None]
    resolved.sort(key=lambda r: r.span[0])  # type: ignore[index]
    if len(resolved) == 1 and index.classes.get(resolved[0].entity_id or "") == "ProductSystem":
        m = TRAVERSE_RE.search(_masked(question, resolved))
        if m:
            hops = [Hop(predicate=p, direction=d, target_class=c) for p, d, c in SECOND_HOP[_noun(m.group("noun"))]]
            return GraphQuery(operation="traverse", subjects=[resolved[0].entity_id or ""],
                              first=Hop(predicate="med:hasPart", direction="outgoing", target_class="Part"),
                              second=hops, pattern="traverse")
    if len(resolved) == 2:
        a, b = resolved[0].entity_id or "", resolved[1].entity_id or ""
        if a == b:
            return None
        masked = _masked(question, resolved)
        m = COMPARE_REL_RE.search(masked)
        if m and index.classes.get(a) == index.classes.get(b):
            noun = m.group("noun").casefold()
            predicate = next(p for k, p in FIRST_HOP.items() if noun.startswith(k))
            if predicate == "med:hasPart" and index.classes.get(a) != "ProductSystem":
                return None
            if predicate == "med:dependsOn" and index.classes.get(a) != "Part":
                return None
            return GraphQuery(operation="compare_relations", subjects=[a, b],
                              first=Hop(predicate=predicate, direction="outgoing"), pattern="compare_relations")
        m = COMPARE_ATTR_RE.search(masked)
        if m:
            cls, attribute = COMPARABLE[(m.group("adj") or m.group("adj2") or m.group("adj3")).casefold()]
            if index.classes.get(a) == cls and index.classes.get(b) == cls:
                return GraphQuery(operation="compare_attribute", subjects=[a, b], attribute=attribute,
                                  pattern="compare_attribute")
    return None
