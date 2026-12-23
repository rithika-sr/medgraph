"""The request-scoped evidence ledger.

Every successful tool result in one agent request is split into evidence items
with stable IDs (E1, E2, ...). The model cites those IDs; the verifier looks
them up here. Rules:

- Only tool results registered in this request become evidence. An ID the
  model invents is not in the ledger, so a claim citing it is rejected.
- Tool errors are recorded but never become evidence.
- A not-found result becomes an ``absence`` item, which can support only a
  nonexistence claim.
- Every item carries the dataset identity the request was verified against,
  so evidence from another dataset is detectable as stale.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Callable

from medgraph.verification.contracts import Evidence

SECTION_LABELS = (
    "Applies to", "Purpose", "Symptom", "Likely cause", "Checks", "Resolution", "Revision note", "Record",
)
_SECTION_RE = re.compile(r"(?:^|(?<=\.)\s+)(" + "|".join(re.escape(s) for s in SECTION_LABELS) + r"):\s")
_ID_CURIE = re.compile(r"^id:[A-Za-z]+/(.+)$")


def split_sections(body: str) -> list[tuple[str, str]]:
    """Labelled sections of an article or procedure body, in order."""
    marks = list(_SECTION_RE.finditer(body or ""))
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
        out.append((m.group(1), body[m.end():end].strip()))
    return out


def plain_id(term: str) -> str:
    """'id:Part/PART-0004' -> 'PART-0004'; other CURIEs unchanged."""
    m = _ID_CURIE.match(term)
    return m.group(1) if m else term


def parse_fact(text: str) -> tuple[str, str, str]:
    s, p, o = text.split(" ", 2)
    return plain_id(s), p, plain_id(o)


def is_node(term: str) -> bool:
    """An entity or class reference, as opposed to a literal value such as a title."""
    return term.startswith(("id:", "med:"))


def _plain(value: Any) -> Any:
    return value if isinstance(value, (str, int, float, bool, type(None))) else str(value)


def _fingerprint(content: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(content, sort_keys=True, default=str).encode()).hexdigest()


def summarize(ev: Evidence) -> str:
    c = ev.content
    t = ev.evidence_type
    if t == "fact":
        basis = c["source"] if c["source"] == "asserted" else f"inferred by {c.get('rule')}"
        return f"{c['s']} {c['p']} {c['o']} ({basis})"
    if t == "listing":
        items = ", ".join(c["items"]) or "none"
        extent = "complete" if c["complete"] else f"first {len(c['items'])} of {c['total']}"
        return f"{c['subject']} {c['predicate']} {c['direction']}: {items} ({extent})"
    if t == "entity_record":
        fields = ", ".join(f"{k}={v}" for k, v in c["fields"].items())
        return f"{c['id']} ({c['class']}) record: {fields}"
    if t == "entity_mention":
        return f"{c['id']} ({c['class']}): {c['label']}"
    if t == "document_section":
        return f"{c['doc']} {c['section']}: {c['text']}"
    if t == "absence":
        return f"{c['id']} not found as {c['class']}"
    if t == "document_outline":
        return f"{c['doc']} sections: {', '.join(c['sections']) or 'none'}"
    if t == "no_match":
        return f"no {c['scope']} contain {c['query']!r}"
    return json.dumps(c, default=str)


class EvidenceLedger:
    def __init__(self, identity: dict[str, Any] | None) -> None:
        self.identity = dict(identity or {})
        self.items: dict[str, Evidence] = {}
        self.errors: list[dict[str, Any]] = []
        self._n = 0

    # --- lookup -----------------------------------------------------------------

    def get(self, evidence_id: str) -> Evidence | None:
        return self.items.get(evidence_id)

    def of_type(self, evidence_type: str) -> list[Evidence]:
        return [e for e in self.items.values() if e.evidence_type == evidence_type]

    def find(self, evidence_type: str, pred: Callable[[dict[str, Any]], bool]) -> list[Evidence]:
        return [e for e in self.of_type(evidence_type) if pred(e.content)]

    def __len__(self) -> int:
        return len(self.items)

    # --- registration -----------------------------------------------------------

    def _add(self, kind: str, source: str, content: dict[str, Any], call_id: str, tool: str,
             location: str) -> Evidence:
        self._n += 1
        ev = Evidence(
            evidence_id=f"E{self._n}",
            evidence_type=kind,  # type: ignore[arg-type]
            source_entity=source,
            content=content,
            dataset_version=self.identity.get("version"),
            dataset_fingerprint=self.identity.get("fingerprint"),
            fingerprint=_fingerprint(content),
            tool_call_id=call_id,
            tool=tool,
            location=location,
        )
        self.items[ev.evidence_id] = ev
        return ev

    def register_error(self, call_id: str, tool: str, error: str) -> None:
        self.errors.append({"tool_call_id": call_id, "tool": tool, "error": error})

    def register(self, call_id: str, tool: str, args: dict[str, Any], result: dict[str, Any]) -> list[Evidence]:
        """Split one successful tool result into evidence items."""
        if not isinstance(result, dict):
            return []
        if result.get("found") is False:
            eid = str(result.get("entity_id", ""))
            return [self._add("absence", eid, {"id": eid, "class": result.get("class_name")}, call_id, tool,
                              "result.found")]
        try:
            return self._register(call_id, tool, args, result)
        except Exception as exc:  # noqa: BLE001 - a result the ledger cannot read is never evidence
            self.register_error(call_id, tool, f"unreadable tool result: {type(exc).__name__}")
            return []

    def _register(self, call_id: str, tool: str, args: dict[str, Any], result: dict[str, Any]) -> list[Evidence]:
        handler = {
            "get_entity": self._from_entity,
            "reason_about": self._from_reasoning,
            "get_relationship": self._from_relationship,
            "search_entities": self._from_search,
            "search_knowledge": self._from_knowledge,
            "list_entities": lambda c, t, a, r: self._from_mentions(c, t, r, "entities"),
        }.get(tool)
        return handler(call_id, tool, args, result) if handler else []

    def _from_search(self, call_id: str, tool: str, args: dict, result: dict) -> list[Evidence]:
        if not result.get("matches") and not result.get("truncated"):
            q = str(args.get("query", ""))
            return [self._add("no_match", q, {"query": q, "scope": "entity names or titles"}, call_id, tool,
                              "result.matches")]
        return self._from_mentions(call_id, tool, result, "matches")

    def _from_knowledge(self, call_id: str, tool: str, args: dict, result: dict) -> list[Evidence]:
        """Each result: a mention of the document, its returned sections, and its about-facts."""
        results = result.get("results", [])
        if not results:
            q = str(args.get("query", ""))
            return [self._add("no_match", q, {"query": q, "scope": "article or procedure sections in scope"},
                              call_id, tool, "result.results")]
        out: list[Evidence] = []
        for i, r in enumerate(results):
            doc = r["doc"]
            out.append(self._add("entity_mention", doc, {"id": doc, "class": r["class"], "label": r["title"]},
                                 call_id, tool, f"result.results[{i}]"))
            for j, sec in enumerate(r.get("sections", [])):
                out.append(self._add("document_section", doc,
                                     {"doc": doc, "section": sec["section"], "text": sec["text"]},
                                     call_id, tool, f"result.results[{i}].sections[{j}]"))
            for j, about in enumerate(r.get("about", [])):
                out.append(self._add("fact", doc, {"s": doc, "p": about["predicate"], "o": about["id"],
                                                   "source": "asserted"}, call_id, tool,
                                     f"result.results[{i}].about[{j}]"))
        return out

    def _from_mentions(self, call_id: str, tool: str, result: dict, key: str) -> list[Evidence]:
        return [
            self._add("entity_mention", m["id"], {"id": m["id"], "class": m["class"], "label": m["label"]},
                      call_id, tool, f"result.{key}[{i}]")
            for i, m in enumerate(result.get(key, []))
        ]

    def _from_entity(self, call_id: str, tool: str, args: dict, result: dict) -> list[Evidence]:
        entity = result["entity"]
        eid, cls = entity["id"], entity["class"]
        fields = {k: _plain(v) for k, v in entity.items()
                  if k not in ("id", "class", "body_text") and not k.endswith(("_id", "_class"))}
        out = [self._add("entity_record", eid, {"id": eid, "class": cls, "fields": fields}, call_id, tool,
                         "result.entity")]
        for label, text in split_sections(entity.get("body_text") or ""):
            out.append(self._add("document_section", eid, {"doc": eid, "section": label, "text": text},
                                 call_id, tool, f"result.entity.body_text#{label}"))
        for i, rel in enumerate(result.get("relationships", [])):
            direction, predicate, _cls, other = rel.split(" ")
            s, o = (eid, other) if direction == "outgoing" else (other, eid)
            out.append(self._add("fact", s, {"s": s, "p": predicate, "o": o, "source": "asserted"},
                                 call_id, tool, f"result.relationships[{i}]"))
        if entity.get("body_text") is not None:
            # Registered last, so the IDs of the items above are unchanged from Mission 04.
            labels = [label for label, _text in split_sections(entity.get("body_text") or "")]
            out.append(self._add("document_outline", eid, {"doc": eid, "sections": labels}, call_id, tool,
                                 "result.entity.body_text"))
        return out

    def _listing(self, call_id: str, tool: str, subject: str, predicate: str, direction: str,
                 facts: list[dict], truncated: int, location: str) -> list[Evidence]:
        """One listing item (registered first), then one fact item per listed fact."""
        parsed = [(parse_fact(f["fact"]), f) for f in facts]
        items = [(o if direction == "outgoing" else s) for (s, _p, o), _f in parsed]
        listing = {"subject": subject, "predicate": predicate, "direction": direction, "items": items,
                   "truncated": truncated, "total": len(items) + truncated, "complete": truncated == 0}
        out = [self._add("listing", subject, listing, call_id, tool, location)]
        for i, ((s, p, o), f) in enumerate(parsed):
            content = {"s": s, "p": p, "o": o, "source": f.get("source", "asserted")}
            if f.get("source") == "inferred":
                content["rule"] = f.get("rule")
                content["from"] = [list(parse_fact(x)) for x in f.get("from", [])]
            out.append(self._add("fact", s, content, call_id, tool, f"{location}[{i}]"))
        return out

    def _from_reasoning(self, call_id: str, tool: str, args: dict, result: dict) -> list[Evidence]:
        subject = plain_id(result["entity"])
        out: list[Evidence] = []
        for predicate, group in result.get("facts_by_predicate", {}).items():
            facts = group.get("outgoing", []) + group.get("incoming", [])
            if facts and not all(is_node(f["fact"].split(" ", 2)[2]) for f in facts):
                continue  # literal attributes (titles, dates): record fields come from get_entity instead
            for direction in ("outgoing", "incoming"):
                if direction in group:
                    out += self._listing(call_id, tool, subject, predicate, direction, group[direction],
                                         int(group.get(f"{direction}_truncated", 0)),
                                         f"result.facts_by_predicate.{predicate}.{direction}")
                elif predicate != "rdf:type":
                    out += self._listing(call_id, tool, subject, predicate, direction, [], 0,
                                         f"result.facts_by_predicate.{predicate}")
        for predicate in result.get("no_facts_for", []):
            for direction in ("outgoing", "incoming"):
                out += self._listing(call_id, tool, subject, predicate, direction, [], 0, "result.no_facts_for")
        return out

    def _from_relationship(self, call_id: str, tool: str, args: dict, result: dict) -> list[Evidence]:
        subject = plain_id(result["entity"])
        predicate = result["predicate"]
        out: list[Evidence] = []
        for direction in ("outgoing", "incoming"):
            if direction in result:
                out += self._listing(call_id, tool, subject, predicate, direction, result[direction],
                                     int(result.get(f"{direction}_truncated", 0)), f"result.{direction}")
            elif f"{direction}_note" in result:
                out += self._listing(call_id, tool, subject, predicate, direction, [], 0, f"result.{direction}_note")
        return out

    # --- what the model sees ----------------------------------------------------

    def index(self, items: list[Evidence]) -> dict[str, str]:
        """Evidence IDs and one-line summaries, appended to the tool message."""
        return {e.evidence_id: summarize(e) for e in items}
