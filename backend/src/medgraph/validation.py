"""Independent validation of an emitted MedGraph dataset.

Checks a dataset (as returned by generate_dataset or read back from storage)
against the authored scenario catalog (scenarios.py) and, for seed 42,
against the hand-authored answer key in data/ground_truth/v1/. It does not
import the generator: rules are re-implemented from their written
description, so a generator bug cannot hide itself.

    uv run python -m medgraph.validation --seed 42
    uv run python -m medgraph.validation --seeds 0-49     # catalog rules only

Rule ids:
  S-01  SHACL conformance of the asserted graph
  S-02  primary keys present, well formed and unique
  C-01  article subject: one DOCUMENTS edge to the scenario's part; title and body agree
  C-02  component/system consistency: incident, procedure and dependency endpoints agree on system
  C-03  lineage: SUPERSEDES links consecutive revisions of one article series
  C-04  supersession direction and chronology: newer -> older, later date, version n+1 -> n
  C-05  no cycles in SUPERSEDES or DEPENDS_ON
  C-06  procedure applicability: one APPLIES_TO edge; title, body and action fit that part
  C-07  incident symptom belongs to the affected part or system
  C-08  referential integrity of foreign keys and relationship endpoints
  C-09  no duplicate edges, article titles or procedure titles
  C-10  required relationships present (article, procedure, incident, work order)
  C-11  engineer assignment follows the responsible department
  C-12  gap preserved: no article documents a part of a gap system
  C-13  work orders created after their incident
  C-14  text stays in domain: no other system named; no v0 template text
  G-01  emitted DOCUMENTS / SUPERSEDES / APPLIES_TO match the answer key exactly (seed 42)
  G-02  positive examples present, negative examples absent (seed 42)
  G-03  answer key agrees with the catalog (symptom components, departments)
  G-04  question corpus is well formed and its evidence exists (seed 42)
  I-01  inference integrity: premises asserted, axioms in ontology, no stated/inferred overlap,
        one pass is a fixpoint, inferred supersedes stays within one series
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from medgraph import scenarios as sc

REPO_ROOT = Path(__file__).resolve().parents[3]
GROUND_TRUTH_DIR = REPO_ROOT / "data" / "ground_truth" / "v1"
SHAPES_FILE = REPO_ROOT / "ontology" / "shapes.ttl"
GROUND_TRUTH_SEED = 42

Row = dict[str, Any]
Dataset = dict[str, list[Row]]

ID_PATTERNS = {
    "DEPARTMENTS": ("department_id", r"DEPT-\d{3}"),
    "HOSPITAL_SITES": ("site_id", r"SITE-\d{3}"),
    "FIELD_SERVICE_ENGINEERS": ("engineer_id", r"FSE-\d{3}"),
    "PRODUCT_SYSTEMS": ("system_id", r"SYS-\d{3}"),
    "PARTS": ("part_id", r"PART-\d{4}"),
    "SERVICE_PROCEDURES": ("procedure_id", r"PROC-\d{3}"),
    "KNOWLEDGE_ARTICLES": ("article_id", r"KA-\d{3}"),
    "INCIDENTS": ("incident_id", r"INC-\d{4}"),
    "WORK_ORDERS": ("work_order_id", r"WO-\d{4}"),
}
CLASS_TABLE = {
    "Part": "PARTS", "ProductSystem": "PRODUCT_SYSTEMS",
    "KnowledgeArticle": "KNOWLEDGE_ARTICLES", "ServiceProcedure": "SERVICE_PROCEDURES",
}
EDGE_CLASSES = {
    "DEPENDS_ON": ("Part", "Part"),
    "SUPERSEDES": ("KnowledgeArticle", "KnowledgeArticle"),
    "DOCUMENTS": ("KnowledgeArticle", "Part"),
    "APPLIES_TO": ("ServiceProcedure", "Part"),
}
# Phrases from the v0 generic sentence templates; none may survive in v1 text.
V0_TEMPLATE_MARKERS = (
    "confirm lockout", "published tolerance", "last 30 days", "within 48 hours",
    "traceability", "approved revision",
)
_REVISION = re.compile(r", revision (\d+)$")


@dataclass(frozen=True)
class Violation:
    rule: str
    subject: str
    message: str

    def __str__(self) -> str:
        return f"{self.rule} {self.subject}: {self.message}"


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


class _Index:
    """Lookups over one dataset, built once per validation run."""

    def __init__(self, data: Dataset) -> None:
        self.data = data
        self.systems = {r["system_id"]: r for r in data["PRODUCT_SYSTEMS"]}
        self.parts = {r["part_id"]: r for r in data["PARTS"]}
        self.articles = {r["article_id"]: r for r in data["KNOWLEDGE_ARTICLES"]}
        self.procedures = {r["procedure_id"]: r for r in data["SERVICE_PROCEDURES"]}
        self.incidents = {r["incident_id"]: r for r in data["INCIDENTS"]}
        self.engineers = {r["engineer_id"]: r for r in data["FIELD_SERVICE_ENGINEERS"]}
        self.edges: dict[str, list[Row]] = defaultdict(list)
        for r in data["ENTITY_RELATIONSHIPS"]:
            self.edges[r["relationship_code"]].append(r)
        self.out: dict[tuple[str, str], list[str]] = defaultdict(list)
        for r in data["ENTITY_RELATIONSHIPS"]:
            self.out[(r["relationship_code"], r["source_id"])].append(r["target_id"])

    def model_of_part(self, part_id: str) -> str | None:
        part = self.parts.get(part_id)
        system = part and self.systems.get(part["part_of_system_id"])
        return system["model_name"] if system else None

    def parts_of_model(self, model: str) -> list[Row]:
        sys_ids = {s for s, r in self.systems.items() if r["model_name"] == model}
        return [p for p in self.data["PARTS"] if p["part_of_system_id"] in sys_ids]


def _ids(table_rows: list[Row], col: str) -> set[str]:
    return {r[col] for r in table_rows}


# --- Schema rules ---------------------------------------------------------------


def check_s01_shacl(data: Dataset) -> list[Violation]:
    from pyshacl import validate
    from rdflib import Graph

    from medgraph.graph.build_graph import build_asserted_graph

    shapes = Graph().parse(SHAPES_FILE, format="turtle")
    conforms, results, _ = validate(build_asserted_graph(data), shacl_graph=shapes)
    if conforms:
        return []
    from rdflib.namespace import RDF, SH

    out = []
    for v in results.subjects(RDF.type, SH.ValidationResult):
        out.append(Violation("S-01", str(results.value(v, SH.focusNode)).rsplit("/", 1)[-1],
                             f"violates shape on {results.value(v, SH.resultPath)}"))
    return out


def check_s02_keys(data: Dataset) -> list[Violation]:
    out = []
    for table, (col, pattern) in ID_PATTERNS.items():
        values = [r.get(col) for r in data.get(table, [])]
        for v in values:
            if not isinstance(v, str) or not re.fullmatch(pattern, v):
                out.append(Violation("S-02", f"{table}.{col}", f"bad id {v!r}"))
        for v, n in Counter(values).items():
            if n > 1:
                out.append(Violation("S-02", str(v), f"duplicate key in {table}"))
    return out


# --- Consistency rules ------------------------------------------------------------


def _article_slot(article_id: str) -> tuple[str, int] | None:
    n = int(article_id.split("-")[1])
    return sc.ARTICLE_PLAN[n - 1] if 1 <= n <= len(sc.ARTICLE_PLAN) else None


def _authored_subjects() -> set[tuple[str, str]]:
    return {(sc.FAILURE_MODE_BY_CODE[s.failure_mode].model, sc.FAILURE_MODE_BY_CODE[s.failure_mode].part)
            for s in sc.SCENARIOS}


def _section(body: str, label: str) -> str | None:
    m = re.search(rf"{label}: (.*?)\.(?: [A-Z][a-z ]+:|$)", body)
    return m.group(1) if m else None


def check_c01_article_subject(ix: _Index) -> list[Violation]:
    out = []
    authored = _authored_subjects()
    series_part: dict[str, set[str]] = defaultdict(set)
    for aid, art in ix.articles.items():
        targets = ix.out.get(("DOCUMENTS", aid), [])
        if len(targets) != 1 or targets[0] not in ix.parts:
            continue  # reported by C-10 / C-08
        part = ix.parts[targets[0]]
        model = ix.model_of_part(part["part_id"])
        slot = _article_slot(aid)
        if slot is None:
            out.append(Violation("C-01", aid, "article id has no slot in the article plan"))
            continue
        code, version = slot
        series_part[code].add(part["part_id"])
        fm = sc.FAILURE_MODE_BY_CODE[sc.SCENARIO_BY_CODE[code].failure_mode]
        if model != fm.model:
            out.append(Violation("C-01", aid, f"documents a {model} part; scenario {code} is about {fm.model}"))
            continue
        installed = {p["name"] for p in ix.parts_of_model(model)}
        if fm.part in installed and part["name"] != fm.part:
            out.append(Violation("C-01", aid, f"documents {part['name']}; scenario {code} is about {fm.part}"))
        if fm.part not in installed and (model, part["name"]) in authored:
            out.append(Violation("C-01", aid, f"substitute {part['name']} is another scenario's subject"))
        title = _norm(art["title"])
        if _norm(part["name"]) not in title or f"({_norm(model)})" not in title:
            out.append(Violation("C-01", aid, "title does not name the documented part and its model"))
        m = _REVISION.search(art["title"])
        if (int(m.group(1)) if m else 1) != version:
            out.append(Violation("C-01", aid, f"title revision does not match plan version {version}"))
        body = art["body_text"]
        if f"applies to: {_norm(part['name'])} on {_norm(model)}." not in _norm(body):
            out.append(Violation("C-01", aid, "body applicability line does not match the documented part"))
        symptom = _section(body, "Symptom")
        if symptom is not None and _norm(symptom) not in {
                _norm(f.symptom) for f in sc.failure_modes_for(model, part["name"])}:
            out.append(Violation("C-01", aid, f"body symptom {symptom!r} is not a symptom of {part['name']}"))
    for code, ids in series_part.items():
        if len(ids) > 1:
            out.append(Violation("C-01", code, f"one article series documents several parts {sorted(ids)}"))
    return out


def check_c02_component_system(ix: _Index) -> list[Violation]:
    out = []
    for inc in ix.incidents.values():
        eid, cls = inc["affects_equipment_id"], inc["affects_equipment_class"]
        name = (ix.parts.get(eid) or {}).get("name") if cls == "Part" else (ix.systems.get(eid) or {}).get("model_name")
        if name is not None and not inc["title"].endswith(f": {name}"):
            out.append(Violation("C-02", inc["incident_id"], f"title names other equipment than {eid}"))
    for r in ix.edges["DEPENDS_ON"]:
        a, b = ix.parts.get(r["source_id"]), ix.parts.get(r["target_id"])
        if a and b and a["part_of_system_id"] != b["part_of_system_id"]:
            out.append(Violation("C-02", f"{r['source_id']}->{r['target_id']}", "DEPENDS_ON crosses systems"))
    for pid, proc in ix.procedures.items():
        for t in ix.out.get(("APPLIES_TO", pid), []):
            model = ix.model_of_part(t)
            if model and f" on {model}" not in proc["title"]:
                out.append(Violation("C-02", pid, f"title names another system than {model}"))
    return out


def _series_key(title: str) -> str:
    return _REVISION.sub("", title)


def check_c03_lineage(ix: _Index) -> list[Violation]:
    out = []
    for r in ix.edges["SUPERSEDES"]:
        a, b = ix.articles.get(r["source_id"]), ix.articles.get(r["target_id"])
        if not (a and b):
            continue
        tag = f"{r['source_id']}->{r['target_id']}"
        if ix.out.get(("DOCUMENTS", a["article_id"])) != ix.out.get(("DOCUMENTS", b["article_id"])):
            out.append(Violation("C-03", tag, "articles document different equipment"))
        if _series_key(a["title"]) != _series_key(b["title"]):
            out.append(Violation("C-03", tag, "articles belong to different series"))
    # every later revision supersedes exactly one article: its predecessor
    for aid, art in ix.articles.items():
        m = _REVISION.search(art["title"])
        n_targets = len(ix.out.get(("SUPERSEDES", aid), []))
        if m and n_targets != 1:
            out.append(Violation("C-03", aid, f"revision {m.group(1)} supersedes {n_targets} articles, expected 1"))
        if not m and n_targets:
            out.append(Violation("C-03", aid, "first revision supersedes another article"))
    return out


def check_c04_direction(ix: _Index) -> list[Violation]:
    out = []
    for r in ix.edges["SUPERSEDES"]:
        a, b = ix.articles.get(r["source_id"]), ix.articles.get(r["target_id"])
        if not (a and b):
            continue
        tag = f"{r['source_id']}->{r['target_id']}"
        if not a["published_on"] > b["published_on"]:
            out.append(Violation("C-04", tag, "superseding article is not newer"))
        va = int(m.group(1)) if (m := _REVISION.search(a["title"])) else 1
        vb = int(m.group(1)) if (m := _REVISION.search(b["title"])) else 1
        if va != vb + 1:
            out.append(Violation("C-04", tag, f"revision {va} supersedes revision {vb}"))
    return out


def _has_cycle(pairs: list[tuple[str, str]]) -> bool:
    graph: dict[str, list[str]] = defaultdict(list)
    for a, b in pairs:
        graph[a].append(b)
    state: dict[str, int] = {}

    def visit(n: str) -> bool:
        state[n] = 1
        for m in graph[n]:
            if state.get(m) == 1 or (m not in state and visit(m)):
                return True
        state[n] = 2
        return False

    return any(n not in state and visit(n) for n in list(graph))


def check_c05_cycles(ix: _Index) -> list[Violation]:
    out = []
    for code in ("SUPERSEDES", "DEPENDS_ON"):
        pairs = [(r["source_id"], r["target_id"]) for r in ix.edges[code]]
        if any(a == b for a, b in pairs) or _has_cycle(pairs):
            out.append(Violation("C-05", code, "relationship has a cycle"))
    return out


def check_c06_procedures(ix: _Index) -> list[Violation]:
    out = []
    for pid, proc in ix.procedures.items():
        targets = ix.out.get(("APPLIES_TO", pid), [])
        if len(targets) != 1 or targets[0] not in ix.parts:
            continue  # C-10 / C-08
        part = ix.parts[targets[0]]
        model = ix.model_of_part(part["part_id"])
        modes = sc.failure_modes_for(model, part["name"])
        if not modes:
            out.append(Violation("C-06", pid, f"no failure mode for {part['name']} on {model}"))
            continue
        title = _norm(proc["title"])
        action = next((a for a in sorted(sc.PROCEDURE_ACTIONS, key=len, reverse=True)
                       if title.startswith(_norm(a) + " ")), None)
        if action is None or title != _norm(f"{action} {part['name']} on {model}"):
            out.append(Violation("C-06", pid, f"title does not name {part['name']} on {model}"))
        elif action not in {a for m in modes for a in m.actions}:
            out.append(Violation("C-06", pid, f"action {action!r} is not plausible for {part['name']}"))
        if f"applies to: {_norm(part['name'])} on {_norm(model)}." not in _norm(proc["body_text"]):
            out.append(Violation("C-06", pid, "body applicability line does not match APPLIES_TO"))
    return out


def check_c07_symptoms(ix: _Index) -> list[Violation]:
    out = []
    for inc in ix.incidents.values():
        symptom = inc["title"].rsplit(": ", 1)[0]
        eid = inc["affects_equipment_id"]
        if inc["affects_equipment_class"] == "Part" and eid in ix.parts:
            model = ix.model_of_part(eid)
            allowed = {_norm(f.symptom) for f in sc.failure_modes_for(model, ix.parts[eid]["name"])}
        elif eid in ix.systems:
            model = ix.systems[eid]["model_name"]
            allowed = {_norm(s) for m, _, syms in _system_types() if m == model for s in syms}
        else:
            continue
        if _norm(symptom) not in allowed:
            out.append(Violation("C-07", inc["incident_id"], f"symptom {symptom!r} does not fit {eid}"))
    return out


def _system_types() -> list[tuple[str, tuple[str, ...], tuple[str, ...]]]:
    """System-level symptom pools (a vocabulary constant of the generator, not its logic)."""
    from medgraph.synthetic_data import SYSTEM_TYPES  # vocabulary constant, not generator logic

    return list(SYSTEM_TYPES)


def check_c08_references(ix: _Index) -> list[Violation]:
    data, out = ix.data, []
    fks = (
        ("FIELD_SERVICE_ENGINEERS", "employed_by_department_id", "DEPARTMENTS", "department_id"),
        ("PRODUCT_SYSTEMS", "installed_at_site_id", "HOSPITAL_SITES", "site_id"),
        ("PARTS", "part_of_system_id", "PRODUCT_SYSTEMS", "system_id"),
        ("WORK_ORDERS", "assigned_to_engineer_id", "FIELD_SERVICE_ENGINEERS", "engineer_id"),
        ("WORK_ORDERS", "addresses_incident_id", "INCIDENTS", "incident_id"),
    )
    for child, col, parent, pk in fks:
        known = _ids(data[parent], pk)
        for r in data[child]:
            if r.get(col) is not None and r[col] not in known:
                out.append(Violation("C-08", f"{child}.{col}", f"{r[col]} does not resolve"))
    for inc in data["INCIDENTS"]:
        table = CLASS_TABLE.get(inc["affects_equipment_class"])
        if table not in ("PARTS", "PRODUCT_SYSTEMS") or inc["affects_equipment_id"] not in _ids(
                data[table], ID_PATTERNS[table][0]):
            out.append(Violation("C-08", inc["incident_id"], "affected equipment does not resolve"))
    for r in data["ENTITY_RELATIONSHIPS"]:
        code = r["relationship_code"]
        tag = f"{code} {r['source_id']}->{r['target_id']}"
        if code not in EDGE_CLASSES:
            out.append(Violation("C-08", tag, "unknown relationship code"))
            continue
        for end, cls in zip(("source", "target"), EDGE_CLASSES[code]):
            table = CLASS_TABLE[cls]
            if r[f"{end}_class"] != cls or r[f"{end}_id"] not in _ids(data[table], ID_PATTERNS[table][0]):
                out.append(Violation("C-08", tag, f"{end} must be an existing {cls}"))
    return out


def check_c09_duplicates(ix: _Index) -> list[Violation]:
    out = []
    keys = Counter((r["relationship_code"], r["source_id"], r["target_id"]) for r in ix.data["ENTITY_RELATIONSHIPS"])
    out += [Violation("C-09", " ".join(k), "duplicate edge") for k, n in keys.items() if n > 1]
    for table in ("KNOWLEDGE_ARTICLES", "SERVICE_PROCEDURES"):
        titles = Counter(_norm(r["title"]) for r in ix.data[table])
        out += [Violation("C-09", table, f"duplicate title {t!r}") for t, n in titles.items() if n > 1]
    return out


def check_c10_required(ix: _Index) -> list[Violation]:
    out = []
    for aid in ix.articles:
        if len(ix.out.get(("DOCUMENTS", aid), [])) != 1:
            out.append(Violation("C-10", aid, "article must document exactly one part"))
    for pid in ix.procedures:
        if len(ix.out.get(("APPLIES_TO", pid), [])) != 1:
            out.append(Violation("C-10", pid, "procedure must apply to exactly one part"))
    for inc in ix.incidents.values():
        if not inc.get("affects_equipment_id"):
            out.append(Violation("C-10", inc["incident_id"], "incident affects nothing"))
    for wo in ix.data["WORK_ORDERS"]:
        if not wo.get("assigned_to_engineer_id") or not wo.get("addresses_incident_id"):
            out.append(Violation("C-10", wo["work_order_id"], "work order missing engineer or incident"))
    return out


def _incident_model(ix: _Index, inc: Row) -> str | None:
    if inc["affects_equipment_class"] == "Part":
        return ix.model_of_part(inc["affects_equipment_id"])
    return (ix.systems.get(inc["affects_equipment_id"]) or {}).get("model_name")


def check_c11_assignment(ix: _Index) -> list[Violation]:
    out = []
    staffed = {e["employed_by_department_id"] for e in ix.engineers.values()}
    for wo in ix.data["WORK_ORDERS"]:
        inc, eng = ix.incidents.get(wo["addresses_incident_id"]), ix.engineers.get(wo["assigned_to_engineer_id"])
        model = inc and _incident_model(ix, inc)
        if not (model and eng):
            continue
        responsible = sc.RESPONSIBLE_DEPARTMENT[model]
        expected = next((d for d in (responsible, sc.FALLBACK_DEPARTMENT) if d in staffed), None)
        if expected and eng["employed_by_department_id"] != expected:
            out.append(Violation("C-11", wo["work_order_id"],
                                 f"assigned to {eng['employed_by_department_id']}, expected {expected}"))
    return out


def check_c12_gaps(ix: _Index) -> list[Violation]:
    out = []
    for r in ix.edges["DOCUMENTS"]:
        if ix.model_of_part(r["target_id"]) in sc.GAP_SYSTEM_MODELS:
            out.append(Violation("C-12", r["source_id"], f"documents {r['target_id']} in a gap system"))
    return out


def check_c13_chronology(ix: _Index) -> list[Violation]:
    out = []
    for wo in ix.data["WORK_ORDERS"]:
        inc = ix.incidents.get(wo["addresses_incident_id"])
        if inc and not wo["created_at"] > inc["created_at"]:
            out.append(Violation("C-13", wo["work_order_id"], "created before its incident"))
    return out


def check_c14_domain_text(ix: _Index) -> list[Violation]:
    out = []
    models = {s["model_name"] for s in ix.systems.values()}
    rows = [(r["article_id"], r) for r in ix.data["KNOWLEDGE_ARTICLES"]] + \
           [(r["procedure_id"], r) for r in ix.data["SERVICE_PROCEDURES"]]
    for rid, r in rows:
        targets = ix.out.get(("DOCUMENTS", rid), []) + ix.out.get(("APPLIES_TO", rid), [])
        own = {ix.model_of_part(t) for t in targets}
        if not own:
            continue  # no subject to compare against; C-10 reports it
        text = f"{r['title']} {r['body_text']}"
        for other in models - own:
            if other in text:
                out.append(Violation("C-14", rid, f"text names another system {other!r}"))
        low = text.casefold()
        for marker in V0_TEMPLATE_MARKERS:
            if marker in low:
                out.append(Violation("C-14", rid, f"v0 template text {marker!r}"))
    return out


CONSISTENCY_RULES: tuple[Callable[[_Index], list[Violation]], ...] = (
    check_c01_article_subject, check_c02_component_system, check_c03_lineage, check_c04_direction,
    check_c05_cycles, check_c06_procedures, check_c07_symptoms, check_c08_references,
    check_c09_duplicates, check_c10_required, check_c11_assignment, check_c12_gaps,
    check_c13_chronology, check_c14_domain_text,
)


# --- Ground-truth rules ------------------------------------------------------------


def load_ground_truth(directory: Path = GROUND_TRUTH_DIR) -> tuple[dict, dict]:
    key = json.loads((directory / "expected_relationships.json").read_text())
    questions = json.loads((directory / "questions.json").read_text())
    return key, questions


def _edge_set(ix: _Index, code: str) -> set[tuple[str, str]]:
    return {(r["source_id"], r["target_id"]) for r in ix.edges[code]}


def check_g01_relationships(ix: _Index, key: dict) -> list[Violation]:
    out = []
    expected = {
        "DOCUMENTS": {(a["id"], a["part_id"]) for a in key["articles"]},
        "SUPERSEDES": {(a["id"], a["supersedes"]) for a in key["articles"] if a["supersedes"]},
        "APPLIES_TO": {(p["id"], p["part_id"]) for p in key["procedures"]},
    }
    for code, want in expected.items():
        got = _edge_set(ix, code)
        out += [Violation("G-01", f"{code} {a}->{b}", "expected edge missing") for a, b in sorted(want - got)]
        out += [Violation("G-01", f"{code} {a}->{b}", "edge not in answer key") for a, b in sorted(got - want)]
    for entry in key["articles"] + key["procedures"]:
        part = ix.parts.get(entry["part_id"])
        if part is None or part["name"] != entry["part"] or ix.model_of_part(part["part_id"]) != entry["model"]:
            out.append(Violation("G-01", entry["id"], f"{entry['part_id']} is not {entry['part']} on {entry['model']}"))
    superseded = {a["supersedes"] for a in key["articles"] if a["supersedes"]}
    for a in key["articles"]:
        if a["current"] == (a["id"] in superseded):
            out.append(Violation("G-01", a["id"], "answer key 'current' flag contradicts its own lineage"))
    return out


def check_g02_examples(ix: _Index, key: dict) -> list[Violation]:
    out = []
    for src, code, tgt in key["positive_examples"]:
        if (src, tgt) not in _edge_set(ix, code):
            out.append(Violation("G-02", f"{src} {code} {tgt}", "positive example missing"))
    for neg in key["negative_examples"]:
        src, code, tgt = neg["edge"]
        if (src, tgt) in _edge_set(ix, code):
            out.append(Violation("G-02", f"{src} {code} {tgt}", f"negative example present: {neg['why']}"))
    return out


def check_g03_catalog(key: dict) -> list[Violation]:
    out = []
    for model, mapping in key["system_symptom_components"].items():
        if model == "note":
            continue
        for symptom, component in mapping.items():
            fm = sc.failure_mode_for_symptom(model, symptom)
            if fm is None or fm.part != component:
                out.append(Violation("G-03", f"{model} / {symptom}",
                                     f"answer key says {component}, catalog says {fm and fm.part}"))
    if key["responsible_departments"] != sc.RESPONSIBLE_DEPARTMENT:
        out.append(Violation("G-03", "responsible_departments", "answer key and catalog disagree"))
    return out


def check_g04_questions(ix: _Index, questions: dict) -> list[Violation]:
    out = []
    labels = questions["labels"]
    known = set(ix.parts) | set(ix.systems) | set(ix.articles) | set(ix.procedures) | set(ix.incidents)
    ids = Counter(q["id"] for q in questions["questions"])
    out += [Violation("G-04", qid, "duplicate question id") for qid, n in ids.items() if n > 1]
    documented = {t for code in ("DOCUMENTS", "APPLIES_TO") for _, t in _edge_set(ix, code)}
    for q in questions["questions"]:
        qid, ev = q["id"], q["expected_evidence"]
        if q["answerability"] not in labels["answerability"] or q["evidence_case"] not in labels["evidence_case"]:
            out.append(Violation("G-04", qid, "unknown label"))
        if q["scenario_id"] is not None and q["scenario_id"] not in sc.SCENARIO_BY_CODE:
            out.append(Violation("G-04", qid, f"unknown scenario {q['scenario_id']}"))
        cited = ev["exact"] + ev["acceptable"] + ev["distractors"]
        for e in cited:
            if e not in known:
                out.append(Violation("G-04", qid, f"cites missing entity {e}"))
        if set(ev["distractors"]) & (set(ev["exact"]) | set(ev["acceptable"])):
            out.append(Violation("G-04", qid, "a distractor is also expected evidence"))
        if q["answerability"] == "answerable" and not ev["exact"]:
            out.append(Violation("G-04", qid, "answerable question has no exact evidence"))
        if q["evidence_case"] == "no_document":
            for e in ev["acceptable"]:
                if e.startswith("PART-") and e in documented:
                    out.append(Violation("G-04", qid, f"{e} is documented, so the gap is not real"))
            if any(e.startswith(("KA-", "PROC-")) for e in ev["exact"]):
                out.append(Violation("G-04", qid, "no_document question cites a document as exact evidence"))
        if q["evidence_case"] == "superseded_only":
            superseded = {t for _, t in _edge_set(ix, "SUPERSEDES")}
            if not any(e in superseded for e in ev["exact"] + ev["acceptable"]):
                out.append(Violation("G-04", qid, "superseded_only question cites no superseded article"))
        if q["evidence_case"] == "insufficient":
            for e in ev["exact"]:
                inc = ix.incidents.get(e)
                if inc and inc["affects_equipment_class"] == "ProductSystem":
                    model = ix.systems[inc["affects_equipment_id"]]["model_name"]
                    fm = sc.failure_mode_for_symptom(model, inc["title"].rsplit(": ", 1)[0])
                    installed = {p["name"] for p in ix.data["PARTS"]
                                 if p["part_of_system_id"] == inc["affects_equipment_id"]}
                    if fm and fm.part in installed:
                        out.append(Violation("G-04", qid, f"{fm.part} is installed, so {e} is not insufficient"))
    return out


# --- Inference rules -----------------------------------------------------------------


def check_i01_inference(data: Dataset) -> list[Violation]:
    from rdflib import Graph

    from medgraph.graph.build_graph import MED, build_asserted_graph
    from medgraph.graph.reasoner import load_ontology, reason

    out = []
    ontology = load_ontology()
    asserted = build_asserted_graph(data)
    inferred, proofs = reason(asserted, ontology)
    overlap = [t for t in inferred if t in asserted]
    if overlap:
        out.append(Violation("I-01", "overlap", f"{len(overlap)} inferred triples are also asserted"))
    for p in proofs:
        for premise in p["from"]:
            if premise not in asserted:
                out.append(Violation("I-01", str(p["inferred"]), "proof premise is not asserted"))
        for axiom in p["axioms"]:
            if axiom not in ontology:
                out.append(Violation("I-01", str(p["inferred"]), "proof axiom is not in the ontology"))
    union = Graph()
    for t in asserted:
        union.add(t)
    for t in inferred:
        union.add(t)
    again, _ = reason(union, ontology)
    extra = [t for t in again if t not in union]
    if extra:
        out.append(Violation("I-01", "fixpoint", f"a second pass adds {len(extra)} triples"))
    for s, _, o in inferred.triples((None, MED.supersedes, None)):
        if set(asserted.objects(s, MED.documents)) != set(asserted.objects(o, MED.documents)):
            out.append(Violation("I-01", f"{s}->{o}", "inferred supersedes crosses article series"))
    return out


# --- Entry points -------------------------------------------------------------------


def validate_dataset(
    data: Dataset,
    *,
    ground_truth: tuple[dict, dict] | None = None,
    shacl: bool = True,
    inference: bool = True,
) -> list[Violation]:
    """Run every rule; ground-truth rules only when ``ground_truth`` is given."""
    out = check_s02_keys(data)
    if shacl:
        out += check_s01_shacl(data)
    ix = _Index(data)
    for rule in CONSISTENCY_RULES:
        out += rule(ix)
    if ground_truth is not None:
        key, questions = ground_truth
        out += check_g01_relationships(ix, key)
        out += check_g02_examples(ix, key)
        out += check_g03_catalog(key)
        out += check_g04_questions(ix, questions)
    if inference:
        out += check_i01_inference(data)
    return out


def _parse_seeds(text: str) -> list[int]:
    if "-" in text:
        lo, hi = text.split("-", 1)
        return list(range(int(lo), int(hi) + 1))
    return [int(s) for s in text.split(",")]


def main(argv: list[str] | None = None) -> int:
    from medgraph.synthetic_data import generate_dataset

    parser = argparse.ArgumentParser(description="Validate generated MedGraph datasets.")
    parser.add_argument("--seed", type=int, default=None, help="one seed (ground truth applies to 42)")
    parser.add_argument("--seeds", default=None, help="range '0-49' or list '1,7,42' (catalog rules only)")
    args = parser.parse_args(argv)
    seeds = _parse_seeds(args.seeds) if args.seeds else [args.seed if args.seed is not None else GROUND_TRUTH_SEED]
    failures = 0
    for seed in seeds:
        gt = load_ground_truth() if seed == GROUND_TRUTH_SEED and not args.seeds else None
        violations = validate_dataset(generate_dataset(seed), ground_truth=gt, inference=len(seeds) == 1)
        label = "catalog + ground truth" if gt else "catalog"
        print(f"seed {seed}: {len(violations)} violations ({label} rules)")
        for v in violations:
            print(f"  {v}")
        failures += bool(violations)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
