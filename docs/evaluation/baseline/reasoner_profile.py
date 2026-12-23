"""Reasoner profile: rule shares, proof sizes, and one-pass completeness.

Run from backend/:  uv run python ../docs/evaluation/baseline/reasoner_profile.py
"""
import collections

from rdflib import Graph, URIRef

from medgraph.graph.build_graph import build_asserted_graph
from medgraph.graph.reasoner import MED, load_ontology, reason
from medgraph.synthetic_data import generate_dataset

OWL = "http://www.w3.org/2002/07/owl#"


def union(*graphs):
    g = Graph()
    for graph in graphs:
        for t in graph:
            g.add(t)
    return g


asserted = build_asserted_graph(generate_dataset(42))
onto = load_ontology()
inferred, proofs = reason(asserted, onto)
by_rule = collections.Counter(p["rule"] for p in proofs)
print("inferred by rule:", dict(by_rule), "| R3 share: %.0f%%" % (100 * by_rule["R3"] / len(proofs)))
print("R1 by property:", dict(collections.Counter(str(p["inferred"][1]).rsplit("#", 1)[-1] for p in proofs if p["rule"] == "R1")))
print("premises per proof:", dict(sorted(collections.Counter((p["rule"], len(p["from"])) for p in proofs).items())))

second, _ = reason(union(asserted, inferred), onto)
print("second pass over asserted+inferred adds:", len(set(second) - set(inferred)))

# Hypothetical ontology change: give the transitive dependsOn an inverse.
onto2 = union(onto)
onto2.add((MED.requiredBy, URIRef(OWL + "inverseOf"), MED.dependsOn))
first2, _ = reason(asserted, onto2)
second2, _ = reason(union(asserted, first2), onto2)
print("with dependsOn inverseOf requiredBy, a second pass adds:", len(set(second2) - set(first2)))
