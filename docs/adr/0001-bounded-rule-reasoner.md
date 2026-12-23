# ADR 0001: A bounded rule reasoner instead of a general OWL engine

- Status: Accepted
- Recorded: 2026-12-23, after the fact. The decision was made when the
  reasoner was first built; this record describes the code as it stands.

## Context

MedGraph's main claim is that every derived fact can be explained. The web app
shows each inferred fact with the facts and axioms it came from, and the agent
reports which facts are inferred. That needs a proof for every inferred triple,
in a form small enough to show on screen.

A general OWL reasoner (for example an OWL 2 RL rule set or a tableau
reasoner) would infer more, but its derivations can be long, can chain through
other inferences, and are not exposed in a form that is easy to display.

## Decision

`backend/src/medgraph/graph/reasoner.py` implements exactly three rules:

- R1: transitivity for properties typed `owl:TransitiveProperty`, using the
  shortest asserted chain (breadth-first search) as the proof.
- R2: `owl:inverseOf`, in both directions.
- R3: `rdf:type` closure over `rdfs:subClassOf`.

Rules read asserted triples only and write to a separate graph. Each inferred
triple has one proof listing the asserted triples and axioms used. Iteration is
sorted so output is deterministic.

## Consequences

- Each proof is one step deep and can be read without following other proofs.
- The output is reproducible and covered by `backend/tests/test_reasoner.py`.
  On seed-42 data it is 813 inferred triples from 865 asserted.
- Inference is deliberately incomplete. Domains and ranges, property chains,
  cardinality and disjointness are not used. Rules read asserted triples only;
  for the current ontology one pass still reaches the fixpoint of the three
  rules, but that would stop holding if a transitive property gained an
  inverse (see `docs/evaluation/REASONER_PROFILE.md`).
- Adding a rule means adding code and tests, not only ontology axioms.

## Alternatives considered

- **owlrl (OWL 2 RL closure in rdflib).** More complete, but it materializes
  everything without per-triple provenance.
- **A rule engine over SPARQL CONSTRUCT queries.** Workable, but provenance
  would still need to be rebuilt in Python, and three rules did not justify the
  extra layer.
