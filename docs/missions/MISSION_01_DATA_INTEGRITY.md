# Mission 01: Scenario-driven synthetic data integrity

- **Status:** Approved 2026-12-23. Implemented 2026-12-23 in local commits (not pushed). The Snowflake reload awaits authorization.
- **Addresses:** F-01, F-02, F-04, F-05, F-06 in
  [ENGINEERING_STATE.md](../engineering/ENGINEERING_STATE.md).

## 0. Approved decisions and conditions

Recorded from the owner's authorization of 2026-12-23. Where a condition
changes the design below, the later sections follow the condition.

| Decision | Ruling | Implementation choice |
| --- | --- | --- |
| R-1 | Approved. Titles, bodies, incident descriptions and relationships may be rewritten; IDs, dates, dependency edges and unrelated attributes are preserved where compatible with semantic correctness. Correctness wins over preserving arbitrary relationships; conflicts are documented. | Section 3.1. Previous fact counts are not a target. |
| R-2 | Conditionally approved: reuse `documents` only if it means the same thing. | It does not. An article is *about* equipment; a procedure *applies to* equipment, which is a statement of validity, not of subject matter. Overloading `documents` would also make "documented by" lists show procedures as documentation. Mission 01 adds the narrowly scoped `med:appliesTo` (ServiceProcedure to Equipment, no inverse, not transitive), within the procedure-linking scope this mission already covers (F-04). `documents` is unchanged. |
| R-3 | Approved with independence requirements. | The answer key is a hand-authored, versioned fixture (`data/ground_truth/v1/`) expressed by names and scenario codes. The verifier checks emitted data against it and against the catalog without calling generator internals. Derived records are labelled as derived. |

Further conditions from the authorization: distinguish six failure modes of
answerability (section 4.3); stable question, scenario and paraphrase-family
identifiers; no Snowflake reload without separate authorization (section
9); no stale recorded agent answers; outstanding Mission 00 items stay
tracked.

Sections 1 to 11 are the design as written before implementation. Where the
build differs, [section 12](#12-implementation-record) records what was built
and why.

## 1. Goal

Replace the random relationships and template text in the synthetic data with
a small, explicit scenario model. Every article, procedure, incident and work
order should be explainable from it. The mission also produces a
machine-readable ground truth that later missions use for questions,
retrieval evaluation and coverage analysis.

Out of scope: new ontology classes (Mission 07), the question corpus beyond a
seed set (Mission 03), retrieval (Mission 05), and any UI work beyond the
synthetic-content notice in section 8.

## 2. Inconsistencies to remediate

Measured on seed 42 with `docs/evaluation/baseline/consistency.py`:

| ID | Problem | Baseline |
| --- | --- | --- |
| F-01 | `DOCUMENTS` targets chosen independently of article subject | 39 of 40 edges miss the subject; 38 cross systems; 24 of 25 articles have no edge to their subject |
| F-02 | `SUPERSEDES` between articles on unrelated subjects | 14 of 15 edges cross systems; 16 of 24 R1 inferences built on them |
| F-04 | Procedures have no relationships | 0 edges for 12 procedures |
| F-05 | Incident symptom drawn from the system pool, not the affected part; engineers assigned at random | for example "NIBP readings inconsistent: Display panel" |
| F-06 | Bodies are 3 or 4 random generic sentences | no symptom, cause or resolution in any body |

## 3. Generation strategy

### 3.1 Stability contract (decision R-1)

Kept byte-identical to the baseline:

- every entity ID and row count;
- every non-text attribute: names of departments, sites, engineers and parts;
  criticality; serial numbers; installation sites; `part_of_system_id`;
  dates and timestamps; severities; statuses; incident targets
  (`affects_equipment_id`, `affects_equipment_class`); `employed_by`;
- all 30 `DEPENDS_ON` edges, so the PART-0004 to PART-0005 to PART-0001 chain
  used by the landing page, README and diagrams is unchanged.

Allowed to change: titles and body text of articles, procedures and
incidents; `assigned_to_engineer_id` on work orders; all `SUPERSEDES` and
`DOCUMENTS` edges.

**How:** the existing `random.Random(seed)` stream keeps every draw it makes
today, in the same order, including draws whose results are no longer used
(they are consumed and discarded, with a comment). All new choices use a
second generator, `random.Random(f"{seed}:scenario")`. A string seed is
hashed deterministically by `random`, independent of `PYTHONHASHSEED`.

### 3.2 Scenario catalog

A new module, `backend/src/medgraph/scenarios.py`, holds hand-written,
invented data. No I/O, no randomness.

For each of the 8 system types and each of the 64 parts in their pools:

```python
FailureMode(
    code="CX64-COLL-01",           # unique, stable
    system_model="CT Scanner Model CX-64",
    part="Collimator assembly",
    symptom="Uneven exposure across the image field",
    cause="Collimator blades not returning to their home position",
    checks=("Run the collimator homing self-test", "Inspect the blade drive linkage"),
    resolution_action="Realign",    # one of PROCEDURE_ACTIONS
    resolution="Realign the blades and repeat the homing test until it passes",
)
```

Rules for the catalog:

- At least one failure mode per pool part; at most three.
- Each of the 24 existing system-level symptoms (3 per type) is the symptom
  of exactly one failure mode, so the current symptom strings stay valid and
  every system-level incident has a root-cause part.
- Text is invented and deliberately generic. No real brand, model, part
  number, standard, regulation, dosage or measured tolerance. Nothing that
  reads as a real device's service procedure.
- Department responsibility is a constant mapping from system type to
  department:

  | Department | System types |
  | --- | --- |
  | DEPT-001 Imaging Field Service | CT, MRI, Ultrasound |
  | DEPT-002 Patient Monitoring Service | Patient Monitor |
  | DEPT-004 Infusion and Respiratory Service | Infusion Pump, Ventilator |
  | DEPT-005 Laboratory Diagnostics Service | Lab Analyzer |
  | DEPT-006 Clinical Engineering Support | Dialysis System |
  | DEPT-003 Surgical Systems Service | none in this dataset |

  DEPT-003 is kept for ID stability and has no work orders. This is stated in
  the docs, not hidden.

### 3.3 Coverage plan for articles

Article IDs, count (25) and publication dates are unchanged. Their subjects
are assigned by a deterministic coverage plan, not drawn independently:

1. **Deliberate gap:** `GAP_SYSTEM_MODELS = ("Infusion Pump Model IP-3",)`
   gets no articles. This is the known-unanswerable area for later coverage
   and refusal tests.
2. **Planted lineage:** four articles share one subject part and failure mode
   and form a supersession chain of depth 3 (needed by the existing
   `test_has_chain_of_depth_three`). The part is chosen by the scenario
   generator among parts that have incidents.
3. **Coverage:** every other system type gets at least one article.
4. **Priority:** remaining articles go to (part, failure mode) pairs that have
   incidents, then to others, without exceeding two articles per failure mode
   outside the planted lineage.

Each article is (subject part, failure mode, topic). The topic keeps today's
draw from `ARTICLE_TOPICS`. Title: `"{topic} {part} ({model})"` as today.

### 3.4 Relationships

| Edge | Rule |
| --- | --- |
| `DOCUMENTS` article to equipment | exactly one edge, to the article's subject part |
| `DOCUMENTS` procedure to equipment | exactly one edge, to the procedure's subject part (decision R-2: widen the domain of `med:documents` from `KnowledgeArticle` to `KnowledgeResource`) |
| `SUPERSEDES` | within a lineage (same subject part and failure mode), each article supersedes the immediately preceding one by date; no other edges |
| `DEPENDS_ON` | unchanged |

### 3.5 Procedures

Subject part and action keep today's draws. Each procedure resolves the
failure modes of its part whose `resolution_action` equals the procedure's
action; if none match, it resolves the part's first failure mode and the
action is not changed. Title format is unchanged.

### 3.6 Incidents and work orders

- Incident on a part: a failure mode of that part (scenario generator).
  Title `"{symptom}: {part}"`.
- Incident on a system: a failure mode of any part of that system. Title
  `"{symptom}: {model}"`. Ground truth records the root-cause part.
- Work order: the original engineer draw is consumed; the assignee is chosen
  by the scenario generator among engineers of the responsible department.
  If that department has no engineers for a seed, fall back to DEPT-006 and
  record the fallback in ground truth.

### 3.7 Body text

Bodies are rendered from the failure mode by topic:

| Topic | Sections |
| --- | --- |
| Troubleshooting, Diagnostic checklist for | Symptom, likely cause, checks |
| Known issue with, Field fix for | Symptom, cause, resolution |
| Preventive maintenance for, Replacement guide for | Checks, resolution |
| Procedure (any action) | Purpose, checks, resolution, record the result |

Every body names its part and model and no other part or model.

## 4. Ground truth

Decision R-3: a separate pure function,

```python
generate_ground_truth(seed: int = 42) -> dict
```

that calls `generate_dataset(seed)` and returns:

| Key | Contents |
| --- | --- |
| `failure_modes` | the catalog entries used by this seed |
| `article_subjects` | article ID to (part ID, failure mode code, topic) |
| `procedure_subjects` | procedure ID to (part ID, resolved failure mode codes) |
| `incident_causes` | incident ID to (failure mode code, root-cause part ID) |
| `lineages` | lists of article IDs, oldest first |
| `department_responsibility` | department ID to system models |
| `gaps` | system models and failure modes with no article |
| `questions` | the seed question set below |

The Snowflake tables keep their shape; ground truth is not loaded into
Snowflake. It is written to `data/ground_truth/seed-42.json` by a CLI
(`python -m medgraph.ground_truth`) and committed, so evaluation datasets can
cite a fixed file.

**Seed question set.** One question per failure mode used in the dataset,
from fixed templates, each with its expected evidence:

| Template | Expected evidence |
| --- | --- |
| "What should I check when {symptom} on the {model}?" | the newest article in the lineage for that failure mode, and procedures that resolve it |
| same, for a failure mode in a gap | `unanswerable: insufficient_evidence` |
| "Tell me about {ID}" for 5 IDs that do not exist | `unanswerable: not_found` |

Mission 03 expands this into the frozen corpus with paraphrases.

## 5. Validation rules

A new module, `backend/src/medgraph/validation.py`, with
`validate(dataset, ground_truth) -> list[Violation]` where each violation has
a rule ID, the offending row or edge, and a message. A CLI prints a report
and exits non-zero on any violation. SHACL stays for structural rules; the
semantic rules live in Python because SHACL cannot compare a relationship
with an article's subject.

**Structural (SHACL, `ontology/shapes.ttl`)**

| Rule | Check |
| --- | --- |
| S-KA-1 | every KnowledgeArticle has exactly one `documents` to a Part |
| S-SP-1 | every ServiceProcedure has exactly one `documents` to a Part |

**Semantic (Python)**

| Rule | Check |
| --- | --- |
| V-DOC-1 | every article's `DOCUMENTS` target is its ground-truth subject part |
| V-DOC-2 | the article title names that part and its system model |
| V-PROC-1 | every procedure's `DOCUMENTS` target is its subject part, and the title names it |
| V-SUP-1 | both ends of a `SUPERSEDES` edge share subject part and failure mode |
| V-SUP-2 | the source is published after the target |
| V-SUP-3 | each lineage is one chain: no article supersedes or is superseded twice |
| V-INC-1 | the incident's symptom belongs to a failure mode of the affected part, or of a part of the affected system |
| V-WO-1 | the assignee belongs to the department responsible for the affected equipment's system type |
| V-TXT-1 | every body names its own part and model |
| V-TXT-2 | no body names a part or model from another system |
| V-TXT-3 | no body contains text outside its failure mode's fields and the fixed section labels |
| V-GAP-1 | no article documents equipment in `GAP_SYSTEM_MODELS` |
| V-Q-1 | every answerable seed question's expected evidence exists and documents the failure mode's part |
| V-Q-2 | every unanswerable seed question has no article for its equipment, or names an ID that does not exist |

## 6. Determinism and reproducibility

- D-1: `generate_dataset(s)` and `generate_ground_truth(s)` are byte-identical
  across runs and processes for the same seed, including with different
  `PYTHONHASHSEED` values (tested in a subprocess).
- D-2: no iteration over sets or unordered dicts affects output; outputs are
  sorted where order is not meaningful.
- D-3: `data/ground_truth/seed-42.json` and the static snapshot are
  regenerated by commands, never edited, and tests fail when they are stale.
- D-4: the stability contract in 3.1 is checked against a fingerprint of the
  stable columns and `DEPENDS_ON` edges, recorded from commit `d7634b9` before
  any change.

## 7. Test fixtures

**Positive**

- Seed 42 passes every rule.
- Seeds 1 to 50 pass every rule (property-style test; it guards against a
  catalog that only works for one seed).

**Deliberately invalid** (one function per mutation, each applied to a copy
of the valid seed-42 dataset; each must produce exactly the listed rule ID
and nothing else):

| Mutation | Expected |
| --- | --- |
| point one article's `DOCUMENTS` at a part of another system | V-DOC-1 |
| rename an article's title to another part | V-DOC-2 |
| drop a procedure's `DOCUMENTS` edge | S-SP-1 |
| add `SUPERSEDES` between two lineages | V-SUP-1 |
| reverse one `SUPERSEDES` edge | V-SUP-2 |
| make one article supersede two others | V-SUP-3 |
| give an incident a symptom from another part | V-INC-1 |
| assign a work order to an engineer of another department | V-WO-1 |
| append another system's part name to a body | V-TXT-2 |
| add an article that documents the gap system | V-GAP-1 |
| remove the evidence article of an answerable question | V-Q-1 |

## 8. Regression protection

- All existing tests pass. Tests whose expected values change are updated,
  never deleted, and each change is listed in the mission record with the
  reason:
  - `test_edge_counts`: `SUPERSEDES` and `DOCUMENTS` counts become values
    derived from ground truth, and the test additionally asserts the exact
    edge sets (stronger than a count).
  - `test_relationship_endpoints_resolve_by_class`: `DOCUMENTS` sources
    become {KnowledgeArticle, ServiceProcedure}; targets become {Part}.
  - `test_reasoner.py` triple counts: new values, recomputed and recorded.
- `test_has_chain_of_depth_three` keeps passing for both `DEPENDS_ON` and
  `SUPERSEDES` (planted lineage).
- The PART-0004 reasoning example, the landing demo (`web/lib/demo.ts`) and
  the three recorded agent questions still produce the same dependency facts.
- The agent's offline tests pass, and the `get_relationship` predicate test
  still matches the ontology.
- Expected count changes on seed 42, to be confirmed by the implementation:
  `SUPERSEDES` 15 to 3 (one planted lineage, unless other lineages form),
  `DOCUMENTS` 40 to 37 (25 articles plus 12 procedures), R1 `supersedes`
  inferences 16 to 3, `dependsOn` inferences unchanged at 8, R3 unchanged.
- **UI:** article and procedure record pages show "Synthetic guidance written
  for this demo. Not instructions for any real device." This is the only UI
  change.

## 9. Snapshot, data and documentation updates

- Regenerate `web/public/snapshot/` and `data/ground_truth/seed-42.json`.
- Reload Snowflake and confirm `drift.py` reports identical fingerprints.
- Re-run `consistency.py`; it must report 0 cross-system `DOCUMENTS` and
  `SUPERSEDES` edges.
- Re-record agent examples only if their answers change.
- Update counts in README, `SYSTEM_DESIGN.md`, diagrams 03 and 05,
  `REASONER_PROFILE.md`, ADR 0001, `PROJECT_STATE.md`.
- Recapture screenshots that show changed data: `entity-graph.jpg`,
  `entity-record.jpg`, `reasoning-proof.jpg`.
- `ontology/medgraph.ttl`: the `documents` domain change (R-2) and its
  comment.
- Mark F-01, F-02, F-04, F-05 and F-06 as resolved in `ENGINEERING_STATE.md`,
  with the new evidence.

## 10. Acceptance tests

| ID | Test | Pass condition |
| --- | --- | --- |
| AT-01 | `python -m medgraph.validation` on seed 42 | exit 0, no violations |
| AT-02 | validation on seeds 1 to 50 | no violations |
| AT-03 | each mutation in section 7 | exactly the expected rule ID |
| AT-04 | stability fingerprint | identical to the fingerprint recorded from `d7634b9` |
| AT-05 | determinism across processes and `PYTHONHASHSEED` | identical bytes |
| AT-06 | `consistency.py` | 0 cross-system `DOCUMENTS` or `SUPERSEDES` edges; every article documents its subject |
| AT-07 | procedures | each has exactly one `DOCUMENTS` edge, to its subject part |
| AT-08 | gap | no article documents an Infusion Pump part; its seed questions are labelled unanswerable |
| AT-09 | full offline suite | passes; changed expectations listed in the mission record |
| AT-10 | live Snowflake suite after reload | passes; `drift.py` fingerprints identical |
| AT-11 | snapshot and ground-truth freshness tests | pass |
| AT-12 | web lint and build | pass |
| AT-13 | PART-0004 record in the static build | lists only articles whose subject is PART-0004, or none; reasoning still shows the R1 proof to PART-0001 |
| AT-14 | live agent suite (`MEDGRAPH_LLM_IT=1`) | passes, or the mission record states why it could not run |
| AT-15 | docs | every count in section 9's files matches the new output |

## 11. Risks

- **Catalog quality.** 64 parts need at least 64 hand-written failure modes.
  Keep them short and generic; review them once for anything that reads like
  real device instructions.
- **Thinner graph.** Fewer `SUPERSEDES` and `DOCUMENTS` edges mean fewer
  inferred facts. This is intended: the old numbers counted noise.
- **Seed robustness.** Some seeds may leave a department without engineers;
  the fallback in 3.6 and the 50-seed test cover this.

## 12. Implementation record

### 12.1 Choices that differ from sections 3 to 10

| Planned | Built | Why |
| --- | --- | --- |
| Procedures linked with `documents` (S-SP-1, V-PROC-1) | `med:appliesTo`, edge code `APPLIES_TO` | Decision R-2: `documents` does not mean applicability |
| `generate_ground_truth(seed)` | Hand-authored `data/ground_truth/v1/` | Decision R-3: independent of the generator |
| Rule ids V-* | S-01, S-02, C-01 to C-14, G-01 to G-04, I-01 (mapping below) | One id per rule in `validation.py`; the V-* checks are all covered |
| Each fixture triggers only its rule (AT-03) | Each fixture is pinned to the exact set of rules it triggers | One defect breaks several invariants (an article pointed at another system breaks its subject, its series and the answer key). Overlaps are recorded in `tests/validation_fixtures.py`; no rule was weakened |
| Synthetic notice on article and procedure pages (section 8) | Not built | A UI change; deferred to Mission 02. The site footer still marks all data synthetic |
| Ground-truth freshness test (AT-11) | Not applicable | Ground truth is authored, not generated; G-01 to G-04 check it instead |

Rule mapping:

| Rule ids from sections 5 and 7 | Implemented as |
| --- | --- |
| V-DOC-1, V-DOC-2, V-TXT-1 | C-01 |
| V-PROC-1 | C-06 |
| V-SUP-1, V-SUP-3 | C-03 |
| V-SUP-2 | C-04 |
| V-INC-1 | C-07 |
| V-WO-1 | C-11 |
| V-TXT-2, V-TXT-3 | C-14 |
| V-GAP-1 | C-12 |
| V-Q-1, V-Q-2 | G-04 |
| S-KA-1, S-SP-1 | `ontology/shapes.ttl`, run by S-01 |
| Not in the plan | C-02 component/system, C-05 cycles, C-08 references, C-09 duplicates, C-10 required links, C-13 chronology, G-01 exact match with the key, G-02 positive and negative examples, G-03 key versus catalog, I-01 inference integrity, S-02 keys |

### 12.2 What changed in the data (seed 42)

| Measure | v0 (`d7634b9`) | v1 |
| --- | --- | --- |
| Asserted triples | 865 | 854 |
| Inferred triples | 813 | 800 |
| R1 (supersedes, dependsOn) | 24 (16, 8) | 11 (3, 8) |
| R2, R3 | 281, 508 | 281, 508 |
| `DEPENDS_ON` / `SUPERSEDES` / `DOCUMENTS` / `APPLIES_TO` | 30 / 15 / 40 / 0 | 30 / 7 / 25 / 12 |
| `DOCUMENTS` edges to the article's own subject | 1 of 40 | 25 of 25 |
| `SUPERSEDES` edges within one subject part | 0 of 15 | 7 of 7 |
| Procedures linked to the part in their title | 0 of 12 | 12 of 12 |
| Part incidents whose symptom fits the part | 3 of 28 | 28 of 28 |
| Work orders in the responsible department | 17 of 80 | 80 of 80 |
| Validator violations (all rules, with the answer key) | 451 over 15 rules | 0 |
| Dataset fingerprint | `f44400d208c399cc…` | `44b905ca8735498e…` |

R2 and R3 are unchanged, as expected. `documents` and `appliesTo` have no
inverse, and no inverse-pair edge changed. R3 depends only on `rdf:type`,
which did not change.

Preserved byte for byte (`test_dataset_stability.py`, seeds 42, 1 and 7):
every ID, name, date, criticality, severity, status, incident target,
engineer department, and all 30 `DEPENDS_ON` edges. The PART-0004 →
PART-0005 → PART-0001 demo chain and its R1 proof are unchanged. The reasoner
is unchanged. A second pass over asserted plus inferred facts still adds 0,
so the completeness statement in the reasoner profile still holds.

Conflicts between preservation and correctness, resolved for correctness:

- **Procedure actions.** Four procedure titles changed action because the
  drawn action did not fit the part: PROC-005 and PROC-011 (gantry bearing),
  PROC-007 (drain valve) and PROC-008 (wash station). Every part keeps the
  part drawn for it.
- **Lineages.** Article ids and dates are kept, but which article supersedes
  which follows the authored plan. No v0 `SUPERSEDES` edge was kept. 14 of
  the 15 crossed systems, and the one same-system edge linked different parts.
- **System incidents.** 22 incidents name only a system. They keep their
  system-level symptom and name no component. The answer key records which
  component each symptom implicates. Where that component is not installed
  (INC-0022, INC-0042), the root cause is labelled insufficient evidence.

### 12.3 Catalog and answer key

- **`scenarios.py`** (authored):
  - 64 failure modes, one or more for every part in every system pool;
  - each of the 24 system symptoms maps to exactly one failure mode;
  - 18 scenarios with 25 article versions in a fixed publication plan; one
    series has 4 revisions, so the depth-3 `SUPERSEDES` chain is kept;
  - department responsibility per system type;
  - the Infusion Pump Model IP-3 as the deliberate gap.
  The text has no numeric limits, dosages, brands or standards.
- **`data/ground_truth/v1/`** (authored by hand):
  - per-article expectations;
  - per-procedure applicability;
  - the symptom-to-component table;
  - responsible departments;
  - gaps;
  - 6 positive and 7 negative relationship examples;
  - 24 questions across 22 paraphrase families, covering every
    `answerability` and `evidence_case` label.
  Its README separates authored from derived records.
- **Other seeds:** when a seed lacks an authored part, a labelled substitute
  is used. This happens on 48 of seeds 0 to 49, 270 substitutions in all.
  The manifest lists them. Catalog rules hold on all 50 seeds.

### 12.4 Verification (2026-12-23)

| Check | Result |
| --- | --- |
| `uv run pytest -q` (offline) | 250 passed, 23 skipped (live), 1 warning (F-13); 273 collected, up from 179 |
| `python -m medgraph.validation --seed 42` | 0 violations |
| Catalog rules, seeds 0 to 49 | 0 violations (`test_catalog_rules_hold_for_many_seeds`) |
| Invalid fixtures | 20 of 20 caught with their pinned rule set; together they exercise all 21 rule ids |
| Determinism | Same dataset digest under `PYTHONHASHSEED` 0 and 12345, seeds 42 and 7 |
| Inference integrity (I-01) | Premises all asserted, axioms all in the ontology, no stated/inferred overlap, fixpoint, supersedes inferences within one series |
| Recorded agent runs | Tool calls replayed against v1: PART-0004 and SYS-999 identical; FSE-001 stale, so removed. Replay is now a test |
| `npm run lint`, `npm run build` | Pass |
| `npm audit` | 0 vulnerabilities |
| Snowflake (read-only) | Holds v0 exactly (fingerprint `f44400d2…`); not reloaded |
| Live Snowflake suite | Not run: Snowflake holds v0, so its results would not be evidence for v1 |
| Live LLM suite | Not run: Ollama not running |
| Static build | Rebuilt in static mode; landing, entity graph, entity record, reasoning proof, how-it-works and mobile screenshots recaptured. Agent screenshots kept: their tool results are unchanged |

### 12.5 Limitations and risks

- **Local live mode is inconsistent until Snowflake is reloaded (F-14).**
- **The answer key covers seed 42 only.** Other seeds are checked against
  catalog rules, not against expected answers.
- **The catalog and the answer key share one author.** They are independent
  of the generator's code, not of the author's understanding of the domain.
  G-03 catches disagreement between the two; it cannot catch a shared
  mistake.
- **24 questions are a foundation, not an evaluation set.** Mission 03 builds
  and freezes the corpus.
- **The hosted demo still serves the v0 snapshot** until it is redeployed.
- **The agent prompt gained one line** describing `med:appliesTo`. It is
  covered by offline scripted-model tests only; the live model is unverified.

### 12.6 Changed test expectations

No test was deleted or loosened. Expectations tied to v0 data changed:

| Test | Was | Now | Why |
| --- | --- | --- | --- |
| `test_reasoner.py::test_asserted_graph_triple_count` | 865 | 854 | 74 relationship rows instead of 85 |
| `test_reasoner.py::test_rule_counts`, `test_asserted_vs_inferred_summary` | R1 24; (865, 813) | R1 11; (854, 800) | Cross-system supersession removed |
| `test_reasoner.py::test_r1_supersedes_depth_four_chain` | KA-013 to KA-001 over 4 random edges | `test_r1_supersedes_lineage_chain`: KA-025 to KA-001 over 3 edges of one series | The v0 chain crossed systems |
| `test_synthetic_data.py::test_relationship_endpoints_resolve_by_class` | `DOCUMENTS` to ProductSystem or Part | `DOCUMENTS` to Part; `APPLIES_TO` ServiceProcedure to Part | Stricter |
| `test_synthetic_data.py::test_edge_counts` | `EDGE_COUNTS` v0 | `EDGE_COUNTS` derived from the article plan | Counts follow the catalog |
| `test_ontology.py` conforming graph | Article documents a system | Article documents a part; a procedure applies to it | New shapes |
| `agent-examples.json` | 3 recorded runs | 2 | FSE-001 run stale |

Added test modules: `test_dataset_stability.py`, `test_validation.py` (with
`validation_fixtures.py`), `test_manifest.py`. Added tests: three SHACL
negative tests in `test_ontology.py`, a lineage check in `test_reasoner.py`,
a recorded-run replay in `test_snapshot.py`, and a loader dry-run test.

### 12.7 Required authorizations

1. Push the local commits to `origin/main`.
2. Reload Snowflake with dataset v1 per
   [SNOWFLAKE_RELOAD_PLAN.md](../engineering/SNOWFLAKE_RELOAD_PLAN.md). After
   it: the live suites, and re-recording the FSE-001 agent example if Ollama
   runs.
3. Redeploy the hosted static demo, a separate decision after 1.

### 12.8 Commits

Local on `main`, not pushed:

| Commit | Subject |
| --- | --- |
| `b96f825` | feat(data): generate dataset v1 from an authored scenario catalog |
| `1d24ce4` | feat(validation): validate datasets against the catalog and an authored answer key |
| `c7ada28` | feat(loader): add a no-connection dry run and the v0 to v1 reload plan |

This record, the state files, diagrams and screenshots are in the docs commit that follows them.
