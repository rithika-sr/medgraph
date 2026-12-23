"""Parse the model's answer plan into typed claims.

The model's final message should be one JSON object:

    {"status": "answer" | "not_found" | "no_information" | "clarify" | "out_of_scope",
     "claims": [{"type": "relationship", "subject": "PART-0004", "predicate": "med:dependsOn",
                 "object": "PART-0005", "basis": "stated", "evidence": ["E2"]}, ...],
     "options": ["PART-0017", "PART-0023"],   # clarify only
     "subject": "SYS-999"}                    # not_found only

Nothing parsed here is trusted: the plan only proposes. A claim that cannot be
read becomes a ``malformed`` claim, which the verifier reports as a
verification error. Field aliases (``field``/``value``, ``items``, ``text``,
``section``) let a small model use the natural word for each claim type.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from medgraph.verification.contracts import Claim

PLAN_KINDS = ("answer", "not_found", "no_information", "clarify", "out_of_scope")
TYPE_ALIASES = {
    "fact": "relationship", "relation": "relationship", "stated_relationship": "relationship",
    "inferred_relationship": "relationship", "class": "classification", "type": "classification",
    "is_a": "classification", "exists": "existence", "not_found": "nonexistence", "absent": "nonexistence",
    "does_not_exist": "nonexistence", "quote": "quotation", "document": "quotation", "list": "collection",
    "members": "collection", "number": "count", "none": "no_relationship", "no_facts": "no_relationship",
    "property": "attribute",
}
KIND_ALIASES = {"answered": "answer", "found": "answer", "unknown": "no_information", "dont_know": "no_information",
                "insufficient": "no_information", "missing": "not_found", "ambiguous": "clarify",
                "clarification": "clarify", "out_of_domain": "out_of_scope"}


@dataclass
class AnswerPlan:
    kind: str
    claims: list[Claim] = field(default_factory=list)
    options: list[str] = field(default_factory=list)
    subject: str | None = None


def _json_object(text: str) -> dict[str, Any] | None:
    stripped = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip())
    start, end = stripped.find("{"), stripped.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(stripped[start:end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _slug(value: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(value or "").strip().lower())


def to_claim(raw: Any, index: int, dataset_identity: str | None) -> Claim:
    claim_id = f"C{index}"
    if not isinstance(raw, dict):
        return Claim(claim_id=claim_id, claim_type="malformed", subject="", object="not an object")
    ctype = _slug(raw.get("type") or raw.get("claim_type"))
    ctype = TYPE_ALIASES.get(ctype, ctype)
    obj = raw.get("object")
    for alias in ("value", "items", "text", "count", "class"):
        if obj is None and alias in raw:
            obj = raw[alias]
    predicate = raw.get("predicate") or raw.get("field") or raw.get("attribute") or raw.get("section")
    if ctype == "classification" and predicate in ("rdf:type", "type", "a"):
        predicate = None
    refs = raw.get("evidence") or raw.get("evidence_refs") or []
    if isinstance(refs, str):
        refs = [refs]
    basis = _slug(raw.get("basis") or "any")
    fields = {
        "claim_id": claim_id,
        "claim_type": ctype or "malformed",
        "subject": str(raw.get("subject") or ""),
        "predicate": None if predicate is None else str(predicate),
        "object": obj,
        "basis": {"asserted": "stated", "explicit": "stated"}.get(basis, basis),
        "direction": _slug(raw.get("direction") or "outgoing"),
        "scope": None if raw.get("scope") is None else _slug(raw.get("scope")),
        "evidence_refs": [str(r) for r in refs],
        "dataset_identity": dataset_identity,
    }
    try:
        return Claim(**fields)
    except ValidationError as exc:
        problem = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        return Claim(claim_id=claim_id, claim_type="malformed", subject=fields["subject"], object=problem)


def _default_type(raw: Any, kind: str) -> Any:
    """In a not_found plan, a claim with no type is a nonexistence claim; nothing else is assumed."""
    if kind == "not_found" and isinstance(raw, dict) and not (raw.get("type") or raw.get("claim_type")):
        return {**raw, "type": "nonexistence"}
    return raw


def parse_plan(text: str, dataset_identity: str | None) -> AnswerPlan | None:
    """The plan in the model's final message, or None if there is no JSON object."""
    data = _json_object(text)
    if data is None:
        return None
    kind = _slug(data.get("status") or data.get("kind") or "answer")
    kind = KIND_ALIASES.get(kind, kind)
    if kind not in PLAN_KINDS:
        kind = "answer"
    raw_claims = data.get("claims") or []
    if not isinstance(raw_claims, list):
        raw_claims = [raw_claims]
    options = data.get("options") or []
    return AnswerPlan(
        kind=kind,
        claims=[to_claim(_default_type(c, kind), i + 1, dataset_identity) for i, c in enumerate(raw_claims)],
        options=[str(o) for o in options] if isinstance(options, list) else [],
        subject=None if data.get("subject") is None else str(data.get("subject")),
    )
