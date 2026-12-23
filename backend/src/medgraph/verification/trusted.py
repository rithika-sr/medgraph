"""An ID-level, read-only view of the verified dataset and the ontology.

The verifier checks claims against two things: the evidence the tools returned
in this request (the ledger) and this view. The view is built from the graph
that ``reconcile.verify`` produced for the configured source, so it is bound to
one dataset identity. Tests build small views from plain data (``from_data``),
which keeps fixtures, including prompt-injection fixtures, apart from the
canonical dataset.

Inferred facts are re-derived here from the asserted triples and the ontology
axioms (R1 transitive, R2 inverse, R3 subclass), so a proof is accepted only if
its premises are asserted and its rule applies, not because the reasoner said so.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterable

from rdflib import OWL, RDF, RDFS, Graph, Literal, URIRef

Triple = tuple[str, str, str]

ONTOLOGY_FILE = Path(__file__).resolve().parents[4] / "ontology" / "medgraph.ttl"
MED_NS = "https://medgraph.dev/ontology#"
ID_NS = "https://medgraph.dev/id/"
PROFILE_RULES = {"R1", "R2", "R3"}

# Record fields a claim may name as attributes, per class. Keys are the field
# names in entity records; identifiers and foreign keys are relationships, not attributes.
ATTRIBUTES: dict[str, tuple[str, ...]] = {
    "Department": ("name",),
    "HospitalSite": ("name", "city", "region"),
    "FieldServiceEngineer": ("name",),
    "ProductSystem": ("model_name", "serial_number"),
    "Part": ("name", "criticality"),
    "ServiceProcedure": ("title",),
    "KnowledgeArticle": ("title", "published_on"),
    "Incident": ("title", "severity", "created_at"),
    "WorkOrder": ("status", "created_at"),
}
LABEL_FIELDS = ("name", "model_name", "title")


def _curie(term: Any) -> str:
    text = str(term)
    if text.startswith(ID_NS):
        return text[len(ID_NS):].split("/", 1)[1]
    if text.startswith(MED_NS):
        return "med:" + text[len(MED_NS):]
    if term == RDF.type:
        return "rdf:type"
    if term == RDFS.subClassOf:
        return "rdfs:subClassOf"
    if term == OWL.inverseOf:
        return "owl:inverseOf"
    if text == str(OWL.TransitiveProperty):
        return "owl:TransitiveProperty"
    return text


@dataclass(frozen=True)
class Ontology:
    object_properties: frozenset[str]
    domain: dict[str, str]
    range: dict[str, str]
    superclasses: dict[str, frozenset[str]]  # class -> all strict superclasses
    transitive: frozenset[str]
    inverse: dict[str, str]  # p -> q where p owl:inverseOf q (both directions)
    axioms: frozenset[Triple]

    def is_a(self, cls: str, other: str) -> bool:
        return cls == other or other in self.superclasses.get(cls, frozenset())


def ontology_from_graph(g: Graph) -> Ontology:
    props = {_curie(p) for p in g.subjects(RDF.type, OWL.ObjectProperty)}
    direct: dict[str, set[str]] = {}
    for c, d in g.subject_objects(RDFS.subClassOf):
        if isinstance(c, URIRef) and isinstance(d, URIRef):
            direct.setdefault(_curie(c), set()).add(_curie(d))

    def closure(c: str) -> frozenset[str]:
        seen: set[str] = set()
        todo = list(direct.get(c, ()))
        while todo:
            d = todo.pop()
            if d not in seen:
                seen.add(d)
                todo.extend(direct.get(d, ()))
        return frozenset(seen)

    inverse: dict[str, str] = {}
    for p, q in g.subject_objects(OWL.inverseOf):
        inverse[_curie(p)] = _curie(q)
        inverse[_curie(q)] = _curie(p)
    axioms = {
        (_curie(s), _curie(p), _curie(o))
        for s, p, o in g
        if p in (RDFS.subClassOf, OWL.inverseOf) or (p == RDF.type and o == OWL.TransitiveProperty)
    }
    return Ontology(
        object_properties=frozenset(props),
        domain={_curie(p): _curie(c) for p, c in g.subject_objects(RDFS.domain) if _curie(p) in props},
        range={_curie(p): _curie(c) for p, c in g.subject_objects(RDFS.range) if _curie(p) in props},
        superclasses={c: closure(c) for c in direct},
        transitive=frozenset(_curie(p) for p in g.subjects(RDF.type, OWL.TransitiveProperty)),
        inverse=inverse,
        axioms=frozenset(axioms),
    )


@lru_cache(maxsize=1)
def load_ontology() -> Ontology:
    return ontology_from_graph(Graph().parse(ONTOLOGY_FILE, format="turtle"))


@dataclass
class TrustedView:
    identity: dict[str, Any]
    entity_class: dict[str, str]           # ID -> class name ("Part")
    asserted: set[Triple]                  # object facts and asserted rdf:type facts
    inferred: dict[Triple, dict[str, Any]]  # inferred triple -> {"rule", "from", "axioms"}
    ontology: Ontology
    record_lookup: Callable[[str, str], dict[str, Any] | None]
    _records: dict[str, dict[str, Any] | None] = field(default_factory=dict, repr=False)

    # --- identity ---------------------------------------------------------------

    @property
    def fingerprint(self) -> str | None:
        return self.identity.get("fingerprint")

    @property
    def version(self) -> str | None:
        return self.identity.get("version")

    # --- entities ---------------------------------------------------------------

    def exists(self, entity_id: str) -> bool:
        return entity_id in self.entity_class

    def class_of(self, entity_id: str) -> str | None:
        return self.entity_class.get(entity_id)

    def types(self, entity_id: str) -> set[str]:
        return {o for (s, p, o) in self._typed(entity_id)}

    def _typed(self, entity_id: str) -> Iterable[Triple]:
        for t in self.asserted:
            if t[0] == entity_id and t[1] == "rdf:type":
                yield t
        for t in self.inferred:
            if t[0] == entity_id and t[1] == "rdf:type":
                yield t

    def record(self, entity_id: str) -> dict[str, Any] | None:
        if entity_id not in self._records:
            cls = self.class_of(entity_id)
            self._records[entity_id] = None if cls is None else self.record_lookup(cls, entity_id)
        return self._records[entity_id]

    def label(self, entity_id: str) -> str | None:
        rec = self.record(entity_id) or {}
        for key in LABEL_FIELDS:
            if rec.get(key):
                return str(rec[key])
        return None

    def labels(self) -> dict[str, str]:
        """Every entity's label (name, model name or title), by ID. Entities without one are left out."""
        out = {}
        for entity_id in self.entity_class:
            label = self.label(entity_id)
            if label:
                out[entity_id] = label
        return out

    # --- facts ------------------------------------------------------------------

    def fact_source(self, triple: Triple) -> str | None:
        if triple in self.asserted:
            return "asserted"
        if triple in self.inferred:
            return "inferred"
        return None

    def listing(self, subject: str, predicate: str, direction: str) -> set[str]:
        """Every object (outgoing) or subject (incoming) for one entity and predicate."""
        out: set[str] = set()
        for s, p, o in list(self.asserted) + list(self.inferred):
            if p != predicate:
                continue
            if direction == "outgoing" and s == subject:
                out.add(o)
            elif direction == "incoming" and o == subject:
                out.add(s)
        return out

    def check_proof(self, triple: Triple) -> tuple[bool, str, dict[str, Any] | None]:
        """Re-derive an inferred triple from asserted premises and ontology axioms.

        Returns (valid, reason, proof). The reasoner's stored proof is read for
        its premises, then every premise and axiom is checked here.
        """
        stored = self.inferred.get(triple)
        if stored is None:
            return False, "the dataset does not infer this fact", None
        rule = stored.get("rule")
        premises = [tuple(t) for t in stored.get("from", [])]
        axioms = [tuple(t) for t in stored.get("axioms", [])]
        proof = {"rule": rule, "premises": [list(t) for t in premises], "axioms": [list(t) for t in axioms]}
        if rule not in PROFILE_RULES:
            return False, f"rule {rule!r} is not in the reasoner profile", proof
        missing = [t for t in premises if t not in self.asserted]
        if missing:
            return False, f"premise not asserted: {' '.join(missing[0])}", proof
        unknown_axioms = [a for a in axioms if a not in self.ontology.axioms]
        if unknown_axioms:
            return False, f"axiom not in the ontology: {' '.join(unknown_axioms[0])}", proof
        s, p, o = triple
        ont = self.ontology
        if rule == "R1":
            # A chain s -> x1 -> ... -> o of asserted facts with one transitive predicate.
            ok = (
                p in ont.transitive and len(premises) >= 2
                and all(t[1] == p for t in premises)
                and premises[0][0] == s and premises[-1][2] == o
                and all(premises[i][2] == premises[i + 1][0] for i in range(len(premises) - 1))
            )
        elif rule == "R2":
            ok = (
                len(premises) == 1 and ont.inverse.get(p) == premises[0][1]
                and premises[0][0] == o and premises[0][2] == s
            )
        else:  # R3
            ok = (
                p == "rdf:type" and len(premises) == 1 and premises[0][0] == s
                and premises[0][1] == "rdf:type" and ont.is_a(premises[0][2], o) and premises[0][2] != o
            )
        if not ok:
            return False, f"the premises do not yield this fact under {rule}", proof
        return True, f"re-derived under {rule}", proof

    # --- construction -----------------------------------------------------------

    @classmethod
    def from_graph(cls, asserted: Graph, proofs: list[dict], identity: dict[str, Any],
                   record_lookup: Callable[[str, str], dict[str, Any] | None],
                   ontology: Ontology | None = None) -> "TrustedView":
        facts: set[Triple] = set()
        entity_class: dict[str, str] = {}
        for s, p, o in asserted:
            if isinstance(o, Literal) or not str(s).startswith(ID_NS):
                continue
            t = (_curie(s), _curie(p), _curie(o))
            facts.add(t)
            if p == RDF.type and str(s).startswith(ID_NS):
                entity_class[t[0]] = str(s)[len(ID_NS):].split("/", 1)[0]
        inferred: dict[Triple, dict[str, Any]] = {}
        for pr in proofs:
            t = tuple(_curie(x) for x in pr["inferred"])
            inferred[t] = {
                "rule": pr["rule"],
                "from": [tuple(_curie(x) for x in f) for f in pr["from"]],
                "axioms": [tuple(_curie(x) for x in a) for a in pr["axioms"]],
            }
        return cls(identity=identity, entity_class=entity_class, asserted=facts, inferred=inferred,
                   ontology=ontology or load_ontology(), record_lookup=record_lookup)

    @classmethod
    def from_data(cls, *, identity: dict[str, Any], entities: dict[str, str], facts: Iterable[Triple],
                  inferred: dict[Triple, dict[str, Any]] | None = None,
                  records: dict[str, dict[str, Any]] | None = None,
                  ontology: Ontology | None = None) -> "TrustedView":
        """A small view from plain data, for isolated fixtures."""
        recs = dict(records or {})
        facts = set(facts) | {(i, "rdf:type", f"med:{c}") for i, c in entities.items()}
        return cls(identity=identity, entity_class=dict(entities), asserted=facts,
                   inferred=dict(inferred or {}), ontology=ontology or load_ontology(),
                   record_lookup=lambda c, i: recs.get(i))


def dataset_view() -> TrustedView:
    """The view of the source the API verified at startup. Raises NotReady.

    Record lookups read the verified rows kept by the readiness check (the rows
    the graph was built from), not the source again: the view and the records
    always share one dataset identity, and checking a claim costs no source query.
    """
    from medgraph.api.readiness import STATE
    from medgraph.understanding.knowledge import knowledge_index

    asserted, _, proofs = STATE.graph()
    index = knowledge_index()

    def lookup(cls: str, entity_id: str) -> dict[str, Any] | None:
        rec = index.record(entity_id)
        return None if rec is None or rec["class"] != cls else dict(rec)

    return TrustedView.from_graph(asserted, proofs, dict(index.identity), lookup)
