"""An in-memory index of the verified dataset rows, bound to one dataset identity.

Built from the typed rows that ``reconcile.verify`` checked against the
manifest at startup (``STATE.dataset()``), so it carries the same identity and
the same freshness as the graph: a change to the source after startup is not
seen until the API restarts (docs/engineering/API.md, readiness). One index is
kept per process, keyed by the dataset fingerprint, so two dataset versions are
never mixed.

The index serves three readers: entity resolution (labels and aliases), the
``search_knowledge`` tool (article and procedure sections), and the trusted
view's record lookups (so the verifier needs no source query).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

from medgraph.api import repository
from medgraph.verification.ledger import split_sections

DOCUMENT_CLASSES = ("KnowledgeArticle", "ServiceProcedure")
# Edge-table codes whose target is the equipment a document covers.
ABOUT_CODES = {"DOCUMENTS": "med:documents", "APPLIES_TO": "med:appliesTo"}


def _table(class_name: str) -> str:
    return repository.CLASSES[class_name].table.rsplit(".", 1)[1]


@dataclass
class Document:
    id: str
    class_name: str
    title: str
    sections: list[tuple[str, str]]
    about: set[str] = field(default_factory=set)        # equipment IDs it documents or applies to
    supersedes: set[str] = field(default_factory=set)   # direct, asserted
    superseded_by: set[str] = field(default_factory=set)
    published_on: str | None = None

    @property
    def current(self) -> bool:
        return not self.superseded_by

    def section(self, label: str) -> str | None:
        for name, text in self.sections:
            if name.casefold() == label.casefold():
                return text
        return None


@dataclass
class KnowledgeIndex:
    identity: dict[str, Any]
    records: dict[str, dict[str, Any]]       # ID -> record fields (with "id" and "class")
    classes: dict[str, str]                  # ID -> class name
    labels: dict[str, str]                   # ID -> label (name, model_name or title)
    system_of_part: dict[str, str]
    parts_of_system: dict[str, list[str]]
    site_of_system: dict[str, str]
    documents: dict[str, Document]
    depends_on: dict[str, list[str]] = field(default_factory=dict)  # part -> parts it depends on (asserted)

    @property
    def fingerprint(self) -> str | None:
        return self.identity.get("fingerprint")

    def record(self, entity_id: str) -> dict[str, Any] | None:
        return self.records.get(entity_id)

    def docs_about(self, entity_id: str) -> list[Document]:
        return sorted((d for d in self.documents.values() if entity_id in d.about), key=lambda d: d.id)

    def lineage(self, doc_id: str) -> list[Document]:
        """Every revision connected to ``doc_id`` by supersedes, oldest first."""
        seen: set[str] = set()
        todo = [doc_id]
        while todo:
            d = todo.pop()
            if d in seen or d not in self.documents:
                continue
            seen.add(d)
            doc = self.documents[d]
            todo.extend(doc.supersedes | doc.superseded_by)
        return sorted((self.documents[d] for d in seen), key=lambda x: (x.published_on or "", x.id))

    def current_of(self, doc_id: str) -> list[Document]:
        return [d for d in self.lineage(doc_id) if d.current]

    @classmethod
    def from_rows(cls, rows: dict[str, list[dict[str, Any]]], identity: dict[str, Any]) -> "KnowledgeIndex":
        records: dict[str, dict[str, Any]] = {}
        classes: dict[str, str] = {}
        labels: dict[str, str] = {}
        for class_name, info in repository.CLASSES.items():
            for row in rows.get(_table(class_name), []):
                eid = str(row[info.id_column])
                records[eid] = {"id": eid, "class": class_name, **row}
                classes[eid] = class_name
                if info.label_column and row.get(info.label_column):
                    labels[eid] = str(row[info.label_column])
        system_of_part = {r["part_id"]: r["part_of_system_id"] for r in rows.get("PARTS", [])}
        parts_of_system: dict[str, list[str]] = {}
        for part, system in sorted(system_of_part.items()):
            parts_of_system.setdefault(system, []).append(part)
        site_of_system = {r["system_id"]: r["installed_at_site_id"] for r in rows.get("PRODUCT_SYSTEMS", [])}
        documents: dict[str, Document] = {}
        for class_name in DOCUMENT_CLASSES:
            for eid, rec in records.items():
                if classes[eid] == class_name:
                    documents[eid] = Document(eid, class_name, labels.get(eid, eid),
                                              split_sections(rec.get("body_text") or ""),
                                              published_on=None if rec.get("published_on") is None
                                              else str(rec["published_on"]))
        depends_on: dict[str, list[str]] = {}
        for edge in rows.get("ENTITY_RELATIONSHIPS", []):
            code, src, dst = edge["relationship_code"], edge["source_id"], edge["target_id"]
            if code == "DEPENDS_ON":
                depends_on.setdefault(src, []).append(dst)
            if code in ABOUT_CODES and src in documents:
                documents[src].about.add(dst)
            elif code == "SUPERSEDES" and src in documents and dst in documents:
                documents[src].supersedes.add(dst)
                documents[dst].superseded_by.add(src)
        return cls(dict(identity), records, classes, labels, system_of_part, parts_of_system, site_of_system,
                   documents, {k: sorted(v) for k, v in depends_on.items()})


_lock = threading.Lock()
_cached: KnowledgeIndex | None = None


def knowledge_index() -> KnowledgeIndex:
    """The index of the verified source, rebuilt only when the dataset identity changes. Raises NotReady."""
    global _cached
    from medgraph.api.readiness import STATE

    rows = STATE.dataset()
    identity = dict(STATE.check().expected or {})
    with _lock:
        if _cached is None or _cached.identity != identity:
            _cached = KnowledgeIndex.from_rows(rows, identity)
        return _cached
