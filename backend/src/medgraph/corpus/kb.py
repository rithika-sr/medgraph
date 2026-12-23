"""Read-only index over dataset v1, used to derive and to check answer keys.

Everything here comes from the generated dataset records and the reasoner's
output. The scenario catalog is used only to phrase questions about components
that are not recorded (missing entities); answer keys never cite the catalog.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import cache
from typing import Any

from medgraph.graph.build_graph import build_asserted_graph
from medgraph.graph.reasoner import load_ontology, reason
from medgraph.manifest import DEFAULT_SEED, EXPECTED_MANIFEST_FILE
from medgraph.synthetic_data import generate_dataset

SECTION_RE = re.compile(r"(Applies to|Purpose|Symptom|Likely cause|Checks|Resolution|Revision note|Record): ")

ID_COLUMNS = {
    "DEPARTMENTS": "department_id",
    "HOSPITAL_SITES": "site_id",
    "FIELD_SERVICE_ENGINEERS": "engineer_id",
    "PRODUCT_SYSTEMS": "system_id",
    "PARTS": "part_id",
    "SERVICE_PROCEDURES": "procedure_id",
    "KNOWLEDGE_ARTICLES": "article_id",
    "INCIDENTS": "incident_id",
    "WORK_ORDERS": "work_order_id",
}


def split_sections(body: str) -> dict[str, str]:
    """'Label: text. Label: text.' into {label: text}."""
    parts = SECTION_RE.split(body)
    sections: dict[str, str] = {}
    for index in range(1, len(parts) - 1, 2):
        sections[parts[index]] = parts[index + 1].strip().rstrip(".").strip()
    return sections


def _local(term: Any) -> str:
    text = str(term)
    return text.rsplit("#", 1)[-1].rsplit("/", 1)[-1]


@dataclass
class KB:
    dataset: dict[str, list[dict[str, Any]]]
    records: dict[str, dict[str, Any]] = field(default_factory=dict)
    table_of: dict[str, str] = field(default_factory=dict)
    sections: dict[str, dict[str, str]] = field(default_factory=dict)
    facts: set[tuple[str, str, str]] = field(default_factory=set)
    inferred: set[tuple[str, str, str]] = field(default_factory=set)

    # ---------------------------------------------------------- derived views
    def __post_init__(self) -> None:
        for table, column in ID_COLUMNS.items():
            for row in self.dataset[table]:
                self.records[row[column]] = row
                self.table_of[row[column]] = table
        for row in self.dataset["KNOWLEDGE_ARTICLES"] + self.dataset["SERVICE_PROCEDURES"]:
            key = row.get("article_id") or row.get("procedure_id")
            self.sections[key] = split_sections(row["body_text"])
        for rel in self.dataset["ENTITY_RELATIONSHIPS"]:
            self.facts.add((rel["source_id"], rel["relationship_code"], rel["target_id"]))
        graph, proofs = reason(build_asserted_graph(self.dataset), load_ontology())
        names = {"dependsOn": "DEPENDS_ON", "supersedes": "SUPERSEDES"}
        for proof in proofs:
            if proof["rule"] != "R1":
                continue
            s, p, o = (_local(t) for t in proof["inferred"])
            self.inferred.add((s, names.get(p, p), o))

    def rel(self, code: str, source: str | None = None, target: str | None = None) -> list[tuple[str, str]]:
        return sorted(
            (s, o)
            for s, p, o in self.facts
            if p == code and (source is None or s == source) and (target is None or o == target)
        )

    # Parts and systems
    def parts(self) -> list[dict[str, Any]]:
        return self.dataset["PARTS"]

    def system(self, system_id: str) -> dict[str, Any]:
        return self.records[system_id]

    def model_of_part(self, part_id: str) -> str:
        return self.system(self.records[part_id]["part_of_system_id"])["model_name"]

    def system_of_model(self, model: str) -> dict[str, Any]:
        return next(s for s in self.dataset["PRODUCT_SYSTEMS"] if s["model_name"] == model)

    def part_named(self, model: str, name: str) -> dict[str, Any] | None:
        system_id = self.system_of_model(model)["system_id"]
        for part in self.parts():
            if part["part_of_system_id"] == system_id and part["name"].lower() == name.lower():
                return part
        return None

    # Articles
    def articles_for_part(self, part_id: str) -> list[str]:
        return [s for s, _ in self.rel("DOCUMENTS", target=part_id)]

    def superseded_by(self, article_id: str) -> str | None:
        found = self.rel("SUPERSEDES", target=article_id)
        return found[0][0] if found else None

    def supersedes(self, article_id: str) -> str | None:
        found = self.rel("SUPERSEDES", source=article_id)
        return found[0][1] if found else None

    def current_article(self, article_id: str) -> str:
        while (newer := self.superseded_by(article_id)) is not None:
            article_id = newer
        return article_id

    def series(self, article_id: str) -> list[str]:
        """Oldest to newest revision of the series that holds the article."""
        head = self.current_article(article_id)
        chain = [head]
        while (older := self.supersedes(chain[-1])) is not None:
            chain.append(older)
        return list(reversed(chain))

    def is_current(self, article_id: str) -> bool:
        return self.superseded_by(article_id) is None

    def current_article_for_part(self, part_id: str) -> str | None:
        current = [a for a in self.articles_for_part(part_id) if self.is_current(a)]
        return current[0] if current else None

    def procedures_for_part(self, part_id: str) -> list[str]:
        return [s for s, _ in self.rel("APPLIES_TO", target=part_id)]

    def part_of_document(self, doc_id: str) -> str | None:
        code = "DOCUMENTS" if doc_id.startswith("KA-") else "APPLIES_TO"
        found = self.rel(code, source=doc_id)
        return found[0][1] if found else None

    # Incidents and work orders
    def incidents_for(self, equipment_id: str) -> list[str]:
        return sorted(i["incident_id"] for i in self.dataset["INCIDENTS"] if i["affects_equipment_id"] == equipment_id)

    def incident_symptom(self, incident_id: str) -> str:
        return self.records[incident_id]["title"].split(": ", 1)[0]

    def article_for_symptom(self, model: str, symptom: str) -> str | None:
        for article in self.dataset["KNOWLEDGE_ARTICLES"]:
            sec = self.sections[article["article_id"]]
            if not self.is_current(article["article_id"]):
                continue
            if sec.get("Symptom", "").lower() == symptom.lower() and model in sec.get("Applies to", ""):
                return article["article_id"]
        return None

    def evidence_exists(self, ref: str) -> bool:
        kind, _, body = ref.partition(":")
        if kind == "doc":
            doc, _, section = body.partition("#")
            if doc not in self.sections:
                return False
            return not section or section in self.sections[doc]
        if kind == "rec":
            return body in self.records
        if kind in ("fact", "inf"):
            triple = tuple(body.split("|"))
            if len(triple) != 3:
                return False
            return triple in (self.facts if kind == "fact" else self.inferred)
        return False


@cache
def load_kb(seed: int = DEFAULT_SEED) -> KB:
    return KB(generate_dataset(seed))


def dataset_identity() -> dict[str, Any]:
    """Dataset identity the corpus is bound to, read from the expected manifest."""
    import json

    manifest = json.loads(EXPECTED_MANIFEST_FILE.read_text(encoding="utf-8"))
    return {
        "dataset_id": manifest["dataset"]["id"],
        "dataset_version": manifest["dataset"]["version"],
        "seed": manifest["dataset"]["seed"],
        "content_fingerprint": manifest["content"]["fingerprint"],
        "graph_fingerprint": manifest["reasoning"]["fingerprint"],
        "expected_manifest": "data/manifests/" + EXPECTED_MANIFEST_FILE.name,
    }

