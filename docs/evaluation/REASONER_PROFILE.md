# Reasoner profile

What `backend/src/medgraph/graph/reasoner.py` computes, measured on seed 42.
Reproduce with `uv run python ../docs/evaluation/baseline/reasoner_profile.py`
from `backend/`.

## Rules

| Rule | Reads | Produces | Count | Premises per proof |
| --- | --- | --- | --- | --- |
| R1 transitivity | asserted edges of `owl:TransitiveProperty` properties | start and end of each shortest asserted chain of length 2 or more | 24 (`supersedes` 16, `dependsOn` 8) | 2 to 4 |
| R2 inverse | asserted object-property edges with an `owl:inverseOf` partner | the reversed edge | 281 | 1 |
| R3 subclass type | asserted `rdf:type` triples | each superclass type | 508 (62% of all inferences) | 1 |

Total: 865 asserted, 813 inferred, one proof each.

## Completeness

- **Fixpoint.** Running the reasoner again over asserted plus inferred triples
  adds 0 triples. For the current ontology, one pass computes the full closure
  of the three rules.
- **Where one pass would fall short.** The rules read asserted triples only.
  If a transitive property gained an inverse (for example `requiredBy` for
  `dependsOn`), the inverses of R1 output would be missed: 8 triples on seed
  42. Any new rule or axiom must come with a fixpoint test.
- **Not used:** `rdfs:domain` and `rdfs:range` for typing, property chains,
  `owl:sameAs`, symmetric or functional properties, cardinality,
  disjointness, and negation. The reasoner never reports an inconsistency.

## Suitability for planned work

| Planned need | Fits the current reasoner? |
| --- | --- |
| Part dependency closure for investigations | Yes (R1 on `dependsOn`) |
| An incident on a part also affecting its system | No: needs a property chain (`affects` then `partOf`). Add as rule R4 with its own proof shape |
| An article about a part documenting its system | No: same chain shape; R4 could cover both |
| Detecting contradictory data (a part in two systems) | No: needs functional-property or disjointness checks; better as a validator than as inference |
| Provenance for generated or inferred facts | Partly: proofs exist for inferences; generated facts have none (Mission 07) |

## Presentation note

Most inferences are type closure (every instance is also a `BusinessEntity`).
When a single headline number is shown, R1 and R2 counts describe the
substantive output better than the total.
