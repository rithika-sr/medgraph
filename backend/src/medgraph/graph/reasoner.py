"""Bounded, explainable reasoner for the MedGraph knowledge graph.

Exactly three rules, each applied to ASSERTED facts in a single pass:

  R1  Transitivity: for every property typed owl:TransitiveProperty in the
      ontology, infer (a P c) when a chain of asserted P edges leads from a to
      c. The proof is the shortest such chain.
  R2  Inverses: for every owl:inverseOf pair (in either direction), infer
      (b Q a) from asserted (a P b).
  R3  Subclass types: infer (x rdf:type D) from asserted (x rdf:type C) when
      C rdfs:subClassOf+ D in the ontology.

Inferred triples go into a NEW graph; the asserted graph is never mutated and
a triple that is already asserted is never reported as inferred. Every
inferred triple carries one proof:

    {"inferred": (s, p, o), "rule": "R1", "from": [asserted triples...],
     "axioms": [ontology triples that licensed the step]}

All iteration is sorted, so results are deterministic.
"""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any

from rdflib import Graph, URIRef
from rdflib.namespace import OWL, RDF, RDFS

from medgraph.graph.build_graph import MED

# Identifies the rule set and its evaluation strategy. Change it whenever the
# rules or their order change; the expected dataset manifest records it.
REASONER_PROFILE = "medgraph-reasoner/1: R1 transitive, R2 inverse, R3 subclass; one pass over asserted triples"

# backend/src/medgraph/graph/reasoner.py -> repo root is parents[4]
ONTOLOGY_FILE = Path(__file__).resolve().parents[4] / "ontology" / "medgraph.ttl"

Triple = tuple[Any, Any, Any]
Proof = dict[str, Any]


def load_ontology(path: Path = ONTOLOGY_FILE) -> Graph:
    """Parse the OWL ontology (Turtle) into a new graph."""
    return Graph().parse(path, format="turtle")


def _key(term_or_triple) -> Any:
    if isinstance(term_or_triple, tuple):
        return tuple(str(t) for t in term_or_triple)
    return str(term_or_triple)


def _sorted_triples(graph: Graph, pattern: tuple) -> list[Triple]:
    return sorted(graph.triples(pattern), key=_key)


def _apply_transitivity(asserted: Graph, ontology: Graph, emit) -> None:
    """R1: shortest asserted chain of length >= 2 for each reachable pair."""
    for prop in sorted(ontology.subjects(RDF.type, OWL.TransitiveProperty), key=_key):
        axiom = (prop, RDF.type, OWL.TransitiveProperty)
        adjacency: dict[Any, list[Any]] = {}
        for s, _, o in _sorted_triples(asserted, (None, prop, None)):
            adjacency.setdefault(s, []).append(o)

        for start in sorted(adjacency, key=_key):
            parent: dict[Any, Any] = {}
            visited = {start}
            queue = deque([start])
            while queue:
                node = queue.popleft()
                for nxt in adjacency.get(node, []):
                    if nxt in visited:
                        continue
                    visited.add(nxt)
                    parent[nxt] = node
                    queue.append(nxt)
                    path: list[Triple] = []
                    cur = nxt
                    while cur != start:
                        path.append((parent[cur], prop, cur))
                        cur = parent[cur]
                    if len(path) >= 2:
                        emit((start, prop, nxt), "R1", list(reversed(path)), [axiom])


def _apply_inverses(asserted: Graph, ontology: Graph, emit) -> None:
    """R2: (a P b) asserted and P inverseOf Q (either direction) -> (b Q a)."""
    inverses: dict[Any, dict[Any, Triple]] = {}
    for p, _, q in _sorted_triples(ontology, (None, OWL.inverseOf, None)):
        axiom = (p, OWL.inverseOf, q)
        inverses.setdefault(p, {}).setdefault(q, axiom)
        inverses.setdefault(q, {}).setdefault(p, axiom)

    for prop in sorted(inverses, key=_key):
        for inverse_prop in sorted(inverses[prop], key=_key):
            axiom = inverses[prop][inverse_prop]
            for s, _, o in _sorted_triples(asserted, (None, prop, None)):
                if isinstance(o, URIRef):
                    emit((o, inverse_prop, s), "R2", [(s, prop, o)], [axiom])


def _superclasses(ontology: Graph, cls: Any) -> list[tuple[Any, list[Triple]]]:
    """All strict superclasses of ``cls`` with the subClassOf axioms reaching them."""
    result: list[tuple[Any, list[Triple]]] = []
    seen = {cls}
    queue = deque([(cls, [])])
    while queue:
        current, chain = queue.popleft()
        for parent in sorted(ontology.objects(current, RDFS.subClassOf), key=_key):
            if parent in seen or not isinstance(parent, URIRef):
                continue
            seen.add(parent)
            parent_chain = chain + [(current, RDFS.subClassOf, parent)]
            result.append((parent, parent_chain))
            queue.append((parent, parent_chain))
    return result


def _apply_subclass_types(asserted: Graph, ontology: Graph, emit) -> None:
    """R3: (x rdf:type C) asserted and C subClassOf+ D -> (x rdf:type D)."""
    cache: dict[Any, list[tuple[Any, list[Triple]]]] = {}
    for x, _, cls in _sorted_triples(asserted, (None, RDF.type, None)):
        if cls not in cache:
            cache[cls] = _superclasses(ontology, cls)
        for superclass, axioms in cache[cls]:
            emit((x, RDF.type, superclass), "R3", [(x, RDF.type, cls)], axioms)


def reason(asserted: Graph, ontology: Graph) -> tuple[Graph, list[Proof]]:
    """Apply R1, R2, R3 to ``asserted``; return (inferred_graph, proofs).

    ``asserted`` is not modified. One proof per inferred triple, sorted by
    the inferred triple.
    """
    proofs: dict[Triple, Proof] = {}

    def emit(triple: Triple, rule: str, sources: list[Triple], axioms: list[Triple]) -> None:
        if triple in asserted or triple in proofs:
            return
        proofs[triple] = {"inferred": triple, "rule": rule, "from": sources, "axioms": axioms}

    _apply_transitivity(asserted, ontology, emit)
    _apply_inverses(asserted, ontology, emit)
    _apply_subclass_types(asserted, ontology, emit)

    inferred = Graph()
    for prefix, namespace in (("med", MED), ("rdf", RDF), ("rdfs", RDFS), ("owl", OWL)):
        inferred.bind(prefix, namespace)
    ordered = [proofs[t] for t in sorted(proofs, key=_key)]
    for proof in ordered:
        inferred.add(proof["inferred"])
    return inferred, ordered
