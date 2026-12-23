"""Entity resolution: map what a question names onto entities of the verified dataset.

Every match is against the verified rows (``KnowledgeIndex``), never a model's
output. The methods, strongest first:

- ``exact_id``: a well-formed ID with a known prefix (``PART-0004``, any case).
  An ID that is not in the dataset is kept as a ``not_found`` reference: it was
  the user's own reference, so a not-found answer about it is relevant.
- ``label``: the full name, model name or title, case and spacing ignored.
- ``model_code``: the code at the end of a system's model name (``CX-64``).
- ``device_type``: the type before "Model" in a model name (``CT Scanner``),
  its leading acronym (``CT``, ``MRI``), the type without the word "System"
  (``Ultrasound``), or one entry of the short documented ``SYNONYMS`` table.
- ``site_word``: the first word of a site name (``Orrinsgate``).
- ``part_name``: every distinctive word of a part name appears in the question
  (``tube cooling pump``; word order is not required).
- ``part_word``: some, but not all, distinctive words of a part name appear
  (``the battery``). Weak: one candidate resolves; candidates on two or more
  systems, with no system named, are ``ambiguous``.

There is no edit-distance or fuzzy matching: a model-style name that matches
no system (``CT Scanner Model CX-80``) is ``unresolved``, never the nearest
system. Nothing here is tuned to a question set: the aliases are derived from
the dataset's own names, plus ``SYNONYMS`` and the word lists below.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from medgraph.understanding.knowledge import KnowledgeIndex

ID_PREFIXES = {
    "DEPT": "Department", "SITE": "HospitalSite", "FSE": "FieldServiceEngineer", "SYS": "ProductSystem",
    "PART": "Part", "PROC": "ServiceProcedure", "KA": "KnowledgeArticle", "INC": "Incident", "WO": "WorkOrder",
}
ID_RE = re.compile(r"\b([A-Za-z]{2,4})-(\d{3,4})\b")
# "<Type words> Model <CODE>": the dataset's own system naming pattern.
MODEL_NAME_RE = re.compile(r"\b((?:[A-Z][\w-]*\s+){1,3}Model\s+[A-Z]{1,4}-\d{1,4})\b")
MODEL_CODE_RE = re.compile(r"\b([A-Z]{2,3}-\d{1,2})\b")

# Common names for a device type that the dataset does not use. Each maps to a
# device type as it appears in a model name. Kept short and listed in the docs.
SYNONYMS = {
    "mr scanner": "MRI System",
    "mri scanner": "MRI System",
    "mr": "MRI System",
    "ultrasound scanner": "Ultrasound System",
    "lab analyser": "Lab Analyzer",
    "analyser": "Lab Analyzer",
}
# Words that never identify a part on their own.
GENERIC_PART_WORDS = {"assembly", "unit", "module"}
COMMON_WORDS = {"main", "power", "input", "drive", "table", "network", "interface", "distribution", "sample",
                "patient", "display", "control"}

TOKEN_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def tokens(text: str) -> list[str]:
    return [singular(t) for t in TOKEN_RE.findall(text.casefold())]


class Reference(BaseModel):
    """One thing the question names, and what it resolved to in the verified dataset."""

    text: str
    kind: str  # id | system | site | part | name
    status: str  # resolved | ambiguous | not_found | unresolved
    entity_id: str | None = None
    class_name: str | None = None
    candidates: list[str] = Field(default_factory=list)
    method: str
    span: tuple[int, int] | None = None
    note: str | None = None


@dataclass
class Resolution:
    references: list[Reference] = field(default_factory=list)

    def resolved(self, kind: str | None = None) -> list[Reference]:
        return [r for r in self.references if r.status == "resolved" and (kind is None or r.kind == kind)]

    def by_status(self, status: str) -> list[Reference]:
        return [r for r in self.references if r.status == status]

    @property
    def ids(self) -> list[str]:
        return [r.entity_id for r in self.resolved() if r.entity_id]


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.casefold()).strip()


def _find_phrase(phrase: str, text: str) -> tuple[int, int] | None:
    m = re.search(r"(?<![\w-])" + re.escape(phrase) + r"(?![\w-])", text, re.IGNORECASE)
    return (m.start(), m.end()) if m else None


def _device_type(model_name: str) -> str:
    return model_name.split(" Model ")[0].strip()


def _type_aliases(device_type: str) -> list[str]:
    out = [device_type]
    first = device_type.split()[0]
    if first.isupper() and len(first) >= 2:
        out.append(first)
    if device_type.endswith(" System"):
        out.append(device_type[: -len(" System")])
    return out


def resolve(question: str, index: KnowledgeIndex) -> Resolution:
    text = question
    masked = list(text)  # spans consumed by stronger matches are blanked for weaker ones
    used = [False] * len(text)
    res = Resolution()

    def consume(span: tuple[int, int]) -> None:
        for i in range(span[0], span[1]):
            masked[i], used[i] = " ", True

    def free(span: tuple[int, int]) -> bool:
        return not any(used[span[0]:span[1]])

    # 1. Entity IDs.
    for m in ID_RE.finditer(text):
        prefix, digits = m.group(1).upper(), m.group(2)
        if prefix not in ID_PREFIXES:
            continue
        eid = f"{prefix}-{digits}"
        found = eid in index.classes
        res.references.append(Reference(
            text=m.group(0), kind="id", status="resolved" if found else "not_found", entity_id=eid,
            class_name=index.classes.get(eid, ID_PREFIXES[prefix]), method="exact_id", span=m.span(),
            note=None if found else f"{eid} is not an ID in the dataset"))
        consume(m.span())

    # 2. Product systems: full model name, model code, device type.
    systems = {eid: label for eid, label in index.labels.items() if index.classes[eid] == "ProductSystem"}
    system_hits: dict[str, Reference] = {}
    for eid, label in sorted(systems.items(), key=lambda kv: -len(kv[1])):
        span = _find_phrase(label, text)
        method = "label"
        if span is None:
            span = _find_phrase(label.split()[-1], text)
            method = "model_code"
        if span is not None and free(span):
            system_hits[eid] = Reference(text=text[span[0]:span[1]], kind="system", status="resolved", entity_id=eid,
                                         class_name="ProductSystem", method=method, span=span)
            consume(span)
    # Model-style names and codes that match no system stay unresolved, never "nearest".
    for m in list(MODEL_NAME_RE.finditer(text)) + list(MODEL_CODE_RE.finditer(text)):
        if free(m.span()):
            res.references.append(Reference(text=m.group(1), kind="name", status="unresolved", method="model_name",
                                            span=m.span(), note="no system in the dataset has this model name"))
            consume(m.span())
    by_type: dict[str, list[str]] = {}
    for eid, label in systems.items():
        by_type.setdefault(_device_type(label), []).append(eid)
    aliases: list[tuple[str, str, str]] = []  # (phrase, device type, method)
    for dtype in by_type:
        aliases += [(a, dtype, "device_type") for a in _type_aliases(dtype)]
    aliases += [(phrase, dtype, "synonym") for phrase, dtype in SYNONYMS.items() if dtype in by_type]
    for phrase, dtype, method in sorted(aliases, key=lambda a: -len(a[0])):
        span = _find_phrase(phrase, text)
        if span is None or not free(span):
            continue
        # An acronym alias must be written in capitals ("CT", not the letters inside a word).
        if phrase.isupper() and text[span[0]:span[1]] != phrase:
            continue
        candidates = sorted(by_type[dtype])
        ref = Reference(text=text[span[0]:span[1]], kind="system", method=method, span=span,
                        class_name="ProductSystem", candidates=candidates,
                        status="resolved" if len(candidates) == 1 else "ambiguous",
                        entity_id=candidates[0] if len(candidates) == 1 else None)
        if ref.entity_id is None or ref.entity_id not in system_hits:
            system_hits[ref.entity_id or phrase] = ref
        consume(span)

    # 3. Sites: full name, or its first word written with a capital.
    site_hits: list[Reference] = []
    for eid, label in index.labels.items():
        if index.classes[eid] != "HospitalSite":
            continue
        span, method = _find_phrase(label, text), "label"
        if span is None:
            word = label.split()[0]
            m = re.search(r"\b" + re.escape(word) + r"\b", text)
            span, method = (m.span(), "site_word") if m else (None, "")
        if span is not None and free(span):
            site_hits.append(Reference(text=text[span[0]:span[1]], kind="site", status="resolved", entity_id=eid,
                                       class_name="HospitalSite", method=method, span=span))
            consume(span)
    # A site narrows an ambiguous device type to the systems installed there.
    for ref in system_hits.values():
        if ref.status == "ambiguous" and site_hits:
            at = [s for s in ref.candidates if index.site_of_system.get(s) in {h.entity_id for h in site_hits}]
            if len(at) == 1:
                ref.status, ref.entity_id = "resolved", at[0]
    res.references += list(system_hits.values()) + site_hits

    # 4. Parts, by the words of their names (whole words, any order).
    context = {r.entity_id for r in res.references if r.kind in ("system", "id") and r.status == "resolved"
               and index.classes.get(r.entity_id or "") == "ProductSystem"}
    words = set(tokens("".join(masked)))
    full: list[tuple[int, str]] = []
    partial: list[tuple[int, str]] = []
    for eid, label in index.labels.items():
        if index.classes[eid] != "Part":
            continue
        distinctive = [w for w in tokens(label) if w not in GENERIC_PART_WORDS]
        hit = [w for w in distinctive if w in words]
        if hit and len(hit) == len(distinctive):
            full.append((len(distinctive), eid))
        else:
            strong = [w for w in hit if w not in COMMON_WORDS]
            if strong:
                partial.append((len(strong), eid))
    method = "part_name"
    if full:
        best = max(n for n, _ in full)
        candidates = sorted(e for n, e in full if n == best)
    elif partial:
        best = max(n for n, _ in partial)
        candidates, method = sorted(e for n, e in partial if n == best), "part_word"
    else:
        candidates = []
    if candidates:
        in_context = [c for c in candidates if index.system_of_part.get(c) in context]
        note = None
        if context and in_context:
            candidates = in_context
        elif context:
            note = "no matching part belongs to the system named"
        shown = ", ".join(index.labels[c] for c in candidates)
        systems_of = {index.system_of_part.get(c) for c in candidates}
        if len(candidates) == 1:
            ref = Reference(text=index.labels[candidates[0]], kind="part", status="resolved",
                            entity_id=candidates[0], class_name="Part", method=method, note=note)
        else:
            ref = Reference(text=shown, kind="part", status="ambiguous", class_name="Part", method=method,
                            candidates=candidates, note=note or (
                                "candidates on one system" if len(systems_of) == 1 else
                                "candidates on more than one system"))
        res.references.append(ref)
    return res
