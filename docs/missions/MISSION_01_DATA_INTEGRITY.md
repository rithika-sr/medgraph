# Mission 01: Scenario-driven synthetic data integrity

- **Status:** Specified, awaiting review. Not started.
- **Blocked on:** review of the Mission 00 findings and decisions R-1, R-2 and
  R-3 in [ROADMAP.md](../../ROADMAP.md).
- **Addresses:** F-01, F-02, F-04, F-05, F-06 in
  [ENGINEERING_STATE.md](../../ENGINEERING_STATE.md).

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
