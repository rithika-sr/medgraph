# Engineering state

The register of verified engineering findings. Established in
[Mission 00](../missions/MISSION_00_BASELINE.md) on 2026-12-23 against
commit `d7634b9`. Capability status is in [PROJECT_STATE.md](../PROJECT_STATE.md);
planned work is in [ROADMAP.md](../ROADMAP.md).

Every finding lists its sources, the evidence that reproduces it, its impact,
a severity, the intended remediation and how the fix will be verified. No
finding was fixed in Mission 00.

[Mission 01](../missions/MISSION_01_DATA_INTEGRITY.md) (2026-12-23) fully
resolved F-01, F-02, F-04 and F-05, and partly resolved F-06 and F-07. It also
added F-14. [Mission 04](../missions/MISSION_04_CLAIM_VERIFICATION.md)
resolved F-03 for the implemented claim types and added F-17, F-18 and F-19.
[Mission 05A](../missions/MISSION_05A_RELIABILITY_RECOVERY.md) partly
resolved F-17, F-18 and F-19 and partly addressed F-08.
[Mission 05](../missions/MISSION_05_RETRIEVAL_AND_COMPOSITION.md) improved
F-18, resolved F-20 and added F-21 and F-22. Each finding has a **Status** line. The Mission 00 evidence below
is kept as the before-state.

## Severity scale

| Severity | Meaning |
| --- | --- |
| High | Makes a visible claim of the project untrue, or blocks a planned capability |
| Medium | Weakens correctness or maintainability; no visible claim is false today |
| Low | Accuracy, hygiene or presentation issue with a small blast radius |

## Reproducing the evidence

The scripts in [docs/evaluation/baseline/](../evaluation/baseline) produce
the numbers below. Run them from `backend/`:

```bash
uv run python ../docs/evaluation/baseline/consistency.py
```

```bash
uv run python ../docs/evaluation/baseline/reasoner_profile.py
```

```bash
uv run python ../docs/evaluation/baseline/grounding.py
```

```bash
uv run python ../docs/evaluation/baseline/drift.py
```

`consistency.py` and `reasoner_profile.py` are offline. `grounding.py` runs
real tools, one of which reads Snowflake. `drift.py` reads Snowflake with the
read-only role.

## Summary

| ID | Finding | Severity | Remediation |
| --- | --- | --- | --- |
| F-01 | `DOCUMENTS` edges ignore what an article is about | High | Resolved, Mission 01 |
| F-02 | `SUPERSEDES` edges ignore article subject; most R1 output rests on them | High | Resolved, Mission 01 |
| F-03 | The agent's "grounded" label rests on an ID-only check | High | Resolved, Mission 04 (claim verifier; badge removed): nine claim types then, twelve since Mission 05A; five more are refused as uncheckable |
| F-04 | Service procedures are isolated from the graph | Medium | Resolved, Mission 01 |
| F-05 | Incident symptoms and work-order assignment ignore the domain | Medium | Resolved, Mission 01 |
| F-06 | Article and procedure text is sampled generic sentences | Medium | Resolved: text Mission 01, per-record notice Mission 02 |
| F-07 | No version or fingerprint ties Snowflake to the graph | Medium | Resolved, Mission 02 (startup reconciliation, graph from verified rows; live verified) |
| F-08 | The agent timeout does not stop the work; no concurrency bound | Medium (High if hosted) | Mission 10 |
| F-09 | No logging, request IDs or metrics | Medium | Mission 10 |
| F-10 | Frontend and contract quality gates are missing | Medium | Mission 10 |
| F-11 | Hosted live agent prerequisites are absent | High for hosting | Mission 11 |
| F-12 | Reasoner profile and headline count need precise wording | Low | Mission 00 (docs) |
| F-13 | pytest emits one benign warning | Low | Mission 10 |
| F-14 | Snowflake held dataset v0 while the code generated v1 | Medium | Resolved, Mission 02: reloaded to v1 on 2026-12-23 ([plan](SNOWFLAKE_RELOAD_PLAN.md)) |
| F-15 | Revision notes announce changes the article text does not contain | Low | Mission 07 or dataset v2; stated in the Mission 03 answer keys |
| F-16 | Question-corpus labels are not human-reviewed; one author for catalogue, data, seeds and rules | Medium for reported scores | Review packet and import tool ready (Mission 04); review not done |
| F-17 | Verified claims are not checked for relevance to the question | Medium | Partly resolved (Mission 05A): structural relevance per claim; semantic relevance not checked |
| F-18 | The local 7B model rarely reaches a verified answer for symptom and how-to questions | Medium | Partly resolved (Missions 05A and 05): routed questions answered without the model; the model path alone 17 of 26 (05A: 14) |
| F-19 | Live LLM suite fell from 8 of 8 (Mission 02) to 5 of 8 with structured answer plans | Medium | Resolved for the suite (8 of 8, four runs), by routing; the suite no longer exercises the model |
| F-20 | The Mission 05A retrieval protocol read the annotated intent at query time and called hit@k "recall@k" | Low (reporting) | Resolved, Mission 05: a runtime protocol with no annotations is primary; both reported |
| F-21 | On the model path the model writes the search query, dropping words graph ranking reads | Low | Open; not measured |
| F-22 | "ultrasound cart" resolves to the Cart caster part (QC-00176) | Low | Open; the obvious rule would break 51 correct dev readings |

---

## F-01: `DOCUMENTS` edges ignore what an article is about

- **Severity:** High. The PART-0004 record, which the README, landing page and
  screenshots feature, lists two articles about unrelated equipment.
- **Sources:** `backend/src/medgraph/synthetic_data.py` (the `DOCUMENTS` loop
  at the end of `generate_dataset`).
- **Cause:** Each article's title is built from one part and its system's
  model, but that subject is kept only as text. The `DOCUMENTS` loop then picks
  a random article and, independently, a random system (40%) or part (60%).
- **Evidence** (`consistency.py`, seed 42):

  | Measure | Result |
  | --- | --- |
  | Edges to the article's own subject part or its system | 1 of 40 |
  | Edges to another part of the same system | 1 of 40 |
  | Edges into a different product system | 38 of 40 |
  | Edges whose article title names the target's product model | 2 of 40 |
  | Articles with no edge to their own subject | 24 of 25 |
  | Articles with no `DOCUMENTS` edge at all | 6 of 25 |

  Seeds 1, 7 and 2026 give 35, 33 and 35 of 40 cross-system edges, so this is
  structural, not a property of seed 42. The external audit reported 39 of 40
  failures; that matches the "own subject" rule (39 of 40 not to the subject
  part or its system). Under the looser "same system" rule it is 38 of 40.

  Visible example: PART-0004 (Collimator assembly, CT Scanner Model CX-64) is
  documented by KA-006 "Field fix for receive coil (MRI System Model MR-15)"
  and KA-025 "Diagnostic checklist for reagent pump (Lab Analyzer Model LA-9)".
- **Impact:** Entity pages, the static snapshot, the `get_entity` and
  `reason_about` tools, and R2's `documents` inverses all present unrelated
  articles as documentation. Any retrieval or coverage evaluation built on
  these edges would measure noise.
- **Remediation:** Generate articles from explicit scenarios and derive
  `DOCUMENTS` from each article's subject (Mission 01, section 3).
- **Verification:** Validator rule V-DOC-1 holds for every edge on seeds 1 to
  50, and the deliberately invalid fixture for it is rejected.
- **Status (Mission 01): resolved.** Each article belongs to an authored
  article series about one part. `DOCUMENTS` is derived from that series: 25
  edges, 25 of 25 to the article's own subject. Validator rules C-01, C-12
  and G-01 hold on seed 42 and C-01 on seeds 0 to 49. The `cross_subject_article`
  fixture (the v0 defect) is rejected. PART-0004 is now documented only by
  KA-022 "Known issue with collimator assembly (CT Scanner Model CX-64)".

## F-02: `SUPERSEDES` edges ignore article subject

- **Severity:** High. Two thirds of the transitive inferences shown as
  reasoning output are built on these edges.
- **Sources:** `synthetic_data.py` (`SUPERSEDES` via `_forward_edges`).
- **Cause:** Candidate pairs are every (newer, older) article pair. Only the
  date order is enforced.
- **Evidence:** 14 of 15 edges link articles about different product systems;
  1 of 15 links articles about the same system; none link articles about the
  same part. All 15 respect publication order. `reasoner_profile.py` shows 16
  of the 24 R1 inferences are `supersedes` chains over these edges.
- **Impact:** Statements like "a CT scanner bearing note supersedes a monitor
  battery note" are presented as knowledge, and the reasoner amplifies them.
- **Remediation:** Supersession only within an article lineage: same subject
  part and same topic family, newer replaces older (Mission 01).
- **Verification:** Validator rule V-SUP-1 and V-SUP-2; the R1 `supersedes`
  count is recomputed and every chain stays within one lineage.
- **Status (Mission 01): resolved.** `SUPERSEDES` only links consecutive
  revisions of one series: 7 edges, 7 of 7 on the same part, newer to older,
  revision n+1 to n. R1 `supersedes` inferences went from 16 to 3, all within
  one series (I-01). Rules C-03, C-04, C-05; four negative fixtures.

## F-03: The "grounded" label rests on an ID-only check

- **Severity:** High. The web app shows "grounded: Every record it names came
  from a tool" next to answers that state unsupported facts.
- **Sources:** `backend/src/medgraph/agent/agent.py` (`_grounding`,
  `ENTITY_ID_RE`), `web/app/agent/page.tsx`.
- **Cause:** The check only requires every substring matching
  `\b[A-Z]{2,5}-\d{3,4}\b` to occur somewhere in the JSON of the tool results.
  It does not check relationships, direction, attributes, numbers, or claims
  without IDs.
- **Evidence** (`grounding.py`, real tool results, crafted answers):

  | Answer | Check |
  | --- | --- |
  | "PART-0002 is a dependency of PART-0004." (reversed) | accepted |
  | "PART-0004 is part of PART-0005." (wrong predicate) | accepted |
  | "PART-0004 has critical criticality and was replaced in 2025." | accepted |
  | "The collimator assembly depends on the X-ray tube and is installed in Quillbrook." | accepted |
  | "SYS-999 is a CT scanner installed at a regional hospital." (after a not-found lookup) | accepted |
  | "PART-0004 has 7 dependencies." | accepted |
  | "PART-0004 depends on PART-0042." | rejected |

  The SYS-999 case passes because the not-found result echoes the requested
  ID: `{"found": false, "class_name": "ProductSystem", "entity_id": "SYS-999"}`.
- **Impact:** The guard prevents invented IDs only. ADR 0002 and the docs say
  so, but the UI label overstates it.
- **Remediation:** Claim-level verification: the model returns structured
  claims, each tied to the facts it cites, and code checks each claim against
  those facts; unanswerable questions get a typed refusal. IDs from not-found
  results do not count as evidence (Mission 04). Until then, consider rewording
  the UI label (decision R-6 in the roadmap).
- **Verification:** Every crafted case above is a regression test that must be
  rejected, plus a frozen evaluation set with a reported unsupported-claim rate.
- **Status (Mission 04): resolved for the implemented claim types.** The
  model returns a JSON answer plan of typed claims citing request-scoped
  evidence IDs; a deterministic verifier checks each claim against the
  evidence and the dataset; the answer is rendered from supported claims only
  (ADR 0007). The seven crafted answers above are regression cases: the six
  unsupported ones are now rejected and the correct control is accepted
  ([MISSION00_REGRESSION.md](../evaluation/verification/MISSION00_REGRESSION.md)).
  The "grounded" badge is gone from the agent page; the API field keeps its
  ID-only meaning. Not covered: paraphrase, causal, temporal, recommendation
  and document-change claims (withheld), and relevance (F-17).

## F-04: Service procedures are isolated from the graph

- **Severity:** Medium.
- **Sources:** `synthetic_data.py` (procedures), `ontology/medgraph.ttl`
  (`ServiceProcedure` has only the datatype property `title`).
- **Evidence:** 12 procedures, 0 relationships touching any of them
  (`consistency.py`). Each procedure's subject part exists only in its title.
- **Impact:** Procedures cannot be reached by graph traversal, tools or
  retrieval evaluation; their records show no connections.
- **Remediation:** Link procedures to their subject equipment and to the
  failure modes they resolve (Mission 01). This needs an ontology change;
  see decision R-2.
- **Verification:** V-PROC-1 (every procedure links to exactly one subject
  part), and the procedure record shows the link in the snapshot.
- **Status (Mission 01): resolved.** New property `med:appliesTo`
  (ServiceProcedure to Equipment), added to the ontology, SHACL (exactly one
  Part), graph builder, API, agent tool enum and snapshot. 12 of 12 procedures
  apply to the part and system named in their title (rule C-06). Failure-mode
  links remain for Mission 07.

## F-05: Incident symptoms and work-order assignment ignore the domain

- **Severity:** Medium.
- **Sources:** `synthetic_data.py` (incidents, work orders).
- **Evidence:** The symptom is drawn from the system's pool even when the
  incident targets one part, giving titles such as "NIBP readings
  inconsistent: Display panel" (INC-0005) and "Helium level dropping: Chiller
  valve" (INC-0001). Work orders go to a random engineer; departments have no
  link to system types, so "Laboratory Diagnostics Service" engineers handle
  CT and ventilator work.
- **Impact:** Investigation scenarios (incident to part to fix) have no
  ground truth to recover.
- **Remediation:** Part-level failure modes with symptoms, and department
  responsibility per system type (Mission 01).
- **Verification:** V-INC-1, V-WO-1.
- **Status (Mission 01): resolved.** Part incidents now report their part's
  own symptom (28 of 28, was 3 of 28; rule C-07). Work orders go to the
  department responsible for the system type (80 of 80, was 17 of 80; rule
  C-11). DEPT-003 is responsible for no system type and has no work orders.

## F-06: Article and procedure text is sampled generic sentences

- **Severity:** Medium.
- **Sources:** `synthetic_data.py` (`GUIDANCE_SENTENCES`, `_sentences`).
- **Evidence:** Bodies are 3 (articles) or 4 (procedures) sentences sampled
  from 12 templates, independent of the topic ("Troubleshooting",
  "Replacement guide for", ...) and of the part. No body states a symptom,
  cause or resolution.
- **Impact:** The text cannot support retrieval or question answering
  evaluation. Some sentences read like real safety instructions for
  life-support device types (ventilators, infusion pumps); the site footer
  marks all data as synthetic, but article pages have no notice of their own.
- **Remediation:** Structured bodies generated from the scenario (symptom,
  likely cause, checks, resolution, safety note marked as fictional), and a
  per-record synthetic notice in the UI (Mission 01).
- **Verification:** V-TXT-1 to V-TXT-3; a UI check that article and
  procedure pages show the notice.
- **Status (Mission 01): partly resolved.** Bodies are rendered from the
  failure mode: applicability, symptom, likely cause, checks, resolution and
  revision notes, all fictional and without numeric limits or dosages. Rule
  C-14 rejects v0 template text and text naming another system. Not done: the
  per-record synthetic notice on article and procedure pages (a UI change,
  deferred to Mission 02; the site footer still marks all data synthetic).
- **Status (Mission 02): resolved.** Knowledge article and service procedure
  pages show a per-record synthetic notice, also on direct visits. Verified
  on the static build.

## F-07: No version or fingerprint ties Snowflake to the graph

- **Severity:** Medium.
- **Sources:** `api/app.py` (`knowledge_graph()` hard-codes
  `generate_dataset(seed=42)`), `load_snowflake.py` (`load_all(seed)` accepts
  any seed), [ADR 0004](../adr/0004-two-read-paths-from-one-seed.md),
  `tests/test_api.py` (live tests compare row counts only).
- **Evidence:** `drift.py` on 2026-12-23: relationships 85 and 85, articles 25
  and 25, with identical SHA-256 fingerprints in Snowflake and the generator.
  The two agree today. Nothing records which seed or generator version was
  loaded, and nothing checks it: loading seed 7 would change every entity
  page while the reasoner kept serving seed 42.
- **Impact:** Silent divergence after any generator change that is not
  followed by a reload, or a reload with another seed.
- **Remediation:** A dataset manifest (generator version, seed, content
  fingerprint per table) written by the loader and the snapshot, checked by
  the API at startup and exposed on `/health` (Mission 02). Alternatives are
  compared in the roadmap.
- **Verification:** A test that loads a mismatched manifest and expects the
  API to report the mismatch; `/health` returns the fingerprint.
- **Status (Mission 01): partly resolved.** `medgraph.manifest` records
  dataset version, catalog version, seed and a SHA-256 per table plus an
  overall fingerprint. The snapshot manifest carries it, and
  `--compare-snowflake` checks Snowflake read-only. Open for Mission 02: the
  API startup check and the fingerprint on `/health`.
- **Status (Mission 02): resolved locally.**
  - The API reads one source, compares every row with the committed expected manifest, and builds the graph from those rows.
  - Seed 7 or v0 rows now give `mismatch` and a 503 on every knowledge route. This is tested, and was observed against Snowflake.
  - The identity is on `GET /ready`; `/health` keeps its contract.
  - A change made after a successful start is still not detected until restart (Mission 10).
  - See ADR 0005.

## F-08: The agent timeout does not stop the work

- **Severity:** Medium locally; High before any hosted live agent.
- **Sources:** `api/app.py` (`asyncio.wait_for(asyncio.to_thread(answer, ...),
  timeout=60)`), `agent/agent.py` (`OpenAI(..., timeout=120)`, `MAX_STEPS = 6`).
- **Evidence:** `asyncio.wait_for` cancels the awaiting coroutine, not the
  worker thread. After a 504 the thread keeps calling the model. Each call can
  take 120 seconds and the OpenAI SDK retries twice by default, for up to six
  steps. Concurrency is bounded only by the default thread pool.
- **Impact:** Under load, abandoned requests keep consuming the model and
  threads. With a paid model this is also unbounded cost.
- **Remediation:** One deadline passed through the loop and to every model
  call, `max_retries` set explicitly, a semaphore on concurrent agent runs,
  and cancellation checks between steps (Mission 10).
- **Verification:** A test with a slow scripted model proves no model call
  starts after the deadline, and a concurrency test proves the bound.
- **Status (Mission 05A):** partly addressed. A 55 s request deadline is
  passed through the model loop; no model call starts with less than 3 s
  left, and each call gets the remaining time as its timeout
  (`test_the_model_loop_stops_at_the_deadline_without_calling_the_model`).
  Not done: cancelling the worker thread after a 504, `max_retries`, and a
  bound on concurrent runs.

## F-09: No logging, request IDs or metrics

- **Severity:** Medium.
- **Sources:** `backend/src/medgraph` (no `logging` usage anywhere).
- **Evidence:** `grep -rn "logging\|logger" backend/src/medgraph` returns
  nothing.
- **Impact:** Agent runs, tool errors, timeouts and Snowflake failures leave
  no trace outside the HTTP response.
- **Remediation:** Structured logs with a request ID, per-run agent records
  (steps, tools, grounded, duration), no secrets or full prompts by default
  (Mission 10).
- **Verification:** A test asserts one structured record per agent run with
  the documented fields and no credential values.

## F-10: Frontend and contract quality gates are missing

- **Severity:** Medium.
- **Sources:** `web/` (no test files), `.github/workflows/ci.yml`,
  `web/lib/api.ts`, `backend/pyproject.toml`.
- **Evidence:**
  - No unit, component or browser tests in `web/`. The screenshot script
    drives Chrome but asserts nothing.
  - Accessibility is covered only by the rules in `eslint-config-next`; no
    automated checks run against rendered pages.
  - TypeScript response types in `web/lib/api.ts` are written by hand; nothing
    checks them against the API's OpenAPI schema. `test_snapshot.py` protects
    the snapshot files, not the types.
  - CI has no dependency scanning. `npm audit` run locally on 2026-12-23
    reported 0 vulnerabilities; no Python audit was run (it would need a new
    tool).
  - No Python linter or type checker is configured.
- **Remediation:** A small browser acceptance suite over the static build, an
  axe check on each page, a contract test comparing the OpenAPI schema with
  the TypeScript types, dependency audit in CI, and ruff (Mission 10).
- **Verification:** The gates run in CI and fail on a seeded violation.

## F-11: Hosted live agent prerequisites are absent

- **Severity:** High for hosting; not a defect of the local project.
- **Sources:** `api/app.py`, [hosted backend plan](HOSTED_BACKEND_PLAN.md),
  [docs/security/HOSTED_LIVE_AGENT.md](../security/HOSTED_LIVE_AGENT.md).
- **Evidence:** No authentication, no rate limiting, a hard-coded CORS origin,
  password authentication to Snowflake, no deadline propagation (F-08), no
  observability (F-09), and tool results passed to the model unfiltered.
- **Remediation:** The requirements in `HOSTED_LIVE_AGENT.md` (Mission 11).
  Any paid hosting or model service needs explicit approval first.
- **Verification:** The release acceptance criteria in
  [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md).

## F-12: Reasoner profile and headline count need precise wording

- **Severity:** Low.
- **Sources:** `graph/reasoner.py`, README, `SYSTEM_DESIGN.md`, ADR 0001.
- **Evidence** (`reasoner_profile.py`):
  - 813 inferred triples: R3 508 (62%), R2 281, R1 24 (supersedes 16,
    dependsOn 8). Every R2 and R3 proof has one premise; R1 proofs have 2 to
    4.
  - A second pass over asserted plus inferred triples adds 0 triples, so for
    the current ontology one pass already reaches the fixpoint of the three
    rules.
  - The single pass is a real limit for other ontologies: giving `dependsOn`
    an inverse would leave 8 inverses of R1 output underived.
  - Domains and ranges, property chains, `owl:sameAs`, symmetric properties,
    cardinality and disjointness are not used. There is no consistency
    checking.
- **Impact:** The docs said rules do not feed each other "for example, R2
  does not create the inverse of an R1 inference", which is true of the code
  but has no effect today. "813 inferred facts" reads larger than the
  substantive part of the output.
- **Remediation:** Corrected in Mission 00: `SYSTEM_DESIGN.md` and ADR 0001
  now state the fixpoint result. The reasoner profile is documented in
  [docs/evaluation/REASONER_PROFILE.md](../evaluation/REASONER_PROFILE.md).
  Future rules must add a fixpoint test.
- **Verification:** `reasoner_profile.py` output matches the documented
  numbers.

## F-13: pytest emits one benign warning

- **Severity:** Low.
- **Evidence:** `UserWarning: Code: _mock_name is not defined in namespace
  XSD`, raised when pytest inspects rdflib's `XSD` namespace object during
  collection. No test is affected.
- **Remediation:** Filter it in pytest configuration with a comment (Mission
  10).

## F-14: Snowflake holds dataset v0 while the code generates v1

- **Severity:** Medium until the reload. It affects local live mode only.
- **Sources:** Mission 01 generator change; `api/app.py` builds the graph from
  the generator, while entity rows come from Snowflake.
- **Evidence:** `medgraph.manifest` fingerprints on 2026-12-23. Snowflake was
  `f44400d2...`, equal to the v0 generator; v1 is `44b905ca...`. Five tables
  differ (see the reload plan).
- **Impact:** A local live run mixes v1 graph facts with v0 titles and
  assignments. Live API tests and live screenshots are not valid v1 evidence
  until the reload. The static demo is built from v1 and is unaffected. At the
  time the hosted demo still served the v0 snapshot; it has served v1 since
  the MVP release on 2026-12-23.
- **Remediation:** Reload per
  [SNOWFLAKE_RELOAD_PLAN.md](SNOWFLAKE_RELOAD_PLAN.md) after
  explicit authorization.
- **Verification:** `uv run python -m medgraph.reconcile --source snowflake`
  exits 0, then the live suite passes.
- **Status (Mission 02): contained, not resolved.** The mix can no longer be
  served: with Snowflake at v0 the API reports `mismatch` and answers 503.
  The read-only preflight is complete; the reload awaits authorization.
- **Status (Mission 02, after the reload): resolved.** Reloaded on
  2026-12-23 with the owner's authorization. `reconcile --source snowflake`
  reports `ready` and the live Snowflake suite passes (313 passed, 8 LLM
  tests skipped).

## F-15: Revision notes announce changes the text does not contain

- **Severity:** Low. Synthetic content, but a revision-history answer that
  trusts the note is wrong about the text.
- **Source:** `scenarios.render_article_body` renders every revision of a
  scenario from the same failure mode; only the revision note differs.
- **Evidence:** Mission 03 compared each revised article with its
  predecessor, ignoring the note. KA-008, KA-016, KA-019, KA-021 and KA-023
  have identical other sections, yet their notes say they add a review, an
  inspection or a check. KA-014 (removes advice found only in notes) and
  KA-025 (no change claimed) are consistent.
- **Impact:** Revision-history questions; retrieval cannot tell revisions
  apart except by the note.
- **Remediation:** Render the added step into the revised body in a dataset
  v2 (Mission 07 or a data mission). Not done now: it would change the v1
  content fingerprint that Snowflake, the snapshot and the corpus are bound to.
- **Mitigation in place:** the corpus's reference answers for these articles
  state the contradiction (ANNOTATION_GUIDELINES section 3). Since Mission 04
  the agent renders a quotation from a revision note with the caveat that the
  note is not proof of the change, and a claim that an article changed is a
  withheld `document_change` claim. The data is unchanged.

## F-16: Question-corpus labels are not human-reviewed

- **Severity:** Medium for any score reported on the corpus.
- **Evidence:** every annotation has status `awaiting_review`; there is no
  `review_log.jsonl`. Answer keys are rule-derived; hand-written labels and
  the rules share an author with the catalogue and the generator.
- **Remediation:** an independent reviewer works through
  `data/questions/v1/review/review_packet.jsonl` (80 questions); corrections
  follow EVALUATION_PROTOCOL section 5.
- **Until then:** results say "against rule-derived keys, not human-reviewed".
- **Status (Mission 05A):** open. The tool now exports a first batch
  (`--batch 20`) and reports completeness (`status`): 0 of 58 dev and 0 of
  22 protected rows reviewed. Mission 05A results carry the qualification.

## F-17: Verified claims are not checked for relevance

- **Severity:** Medium. An answer can consist only of true, supported claims
  that do not answer the question.
- **Evidence:** Mission 04 offline live run
  ([live_dev_run_offline.json](../evaluation/verification/live_dev_run_offline.json)).
  QC-00341 "Where is CT Scanner Model CX-80?": the model invented SYS-084,
  looked it up, and the verified answer is "SYS-084 was not found in the
  dataset." It is true, and the run counts as a behaviour match, but it is
  not about the system asked for. QC-00001 and QC-00003 (ambiguous, should ask
  for clarification) were answered with verified quotations from one article.
- **Cause:** The verifier checks each claim against evidence, not against the
  question. Nothing checks that the subject of the answer is the entity the
  question names.
- **Remediation:** Resolve question mentions to entities before the agent
  runs (Mission 05 retrieval), and require the answer's subjects to include
  them; route questions with several matching entities to clarification.
- **Verification:** A relevance check over the dev live run, with QC-00341
  rejected.
- **Status (Mission 05A): partly resolved.** Questions are read into a
  QuestionSpec and references resolved before anything runs; a model-written
  ID never becomes a user reference. Each supported claim is judged core,
  supporting or off_question by entity, predicate, direction, class and
  section; off-question claims are not rendered. QC-00341 is now answered
  "No entity in the dataset is named CT Scanner Model CX-80"; QC-00001 and
  QC-00003 now ask which device. Routed dev answers: 222 relevant, 0 not
  relevant, 6 not checked (of 228). Not resolved: whether a quotation from
  the right section of the right document answers a "why" is not judged.

## F-18: The local model rarely reaches a verified answer for symptom questions

- **Severity:** Medium for the live agent; does not affect correctness of what
  is shown.
- **Evidence:** Mission 04 live runs with `qwen2.5:7b`: answer-key coverage 2
  of 16 claims offline; 6 of 26 runs used all 6 steps without a plan, mostly
  repeated `search_entities` calls with label words.
- **Cause:** `search_entities` matches labels, not symptoms or article text;
  the model has no retrieval tool for document content (Mission 05).
- **Remediation:** Mission 05 retrieval; re-measure.
- **Status (Mission 05A): partly resolved.** A BM25 section index and the
  `search_knowledge` tool, plus document routes: symptom and how-to questions
  that name or describe a documented part are answered without the model
  (live dev: 26 of 26 expected behaviour, 8 of 16 answer-key claims). With
  routing off, the model alone reaches 14 of 26 and 3 of 16, against 9 of 26
  and 2 of 16 in Mission 04. Open: the model path for wording no route reads.
- **Status (Mission 05):** with graph-enhanced `search_knowledge` and
  composed queries, the model path alone reaches 17 of 26 in two runs (53 and
  56 model calls), 4 of 14 answer-key claims on the questions that finished.
  It still answers ambiguous questions without asking, and QC-00131 hits the
  model request timeout in both runs.

## F-19: Live LLM suite fell from 8 of 8 to 5 of 8

- **Severity:** Medium. No false statement is shown, but three questions the
  prose agent answered correctly now get a wrong-direction answer, an
  abstention or a timeout.
- **Evidence:** `MEDGRAPH_LLM_IT=1 uv run pytest -k live tests/test_agent.py
  tests/test_agent_api.py`, offline source, `qwen2.5:7b`, run twice on
  2026-12-23 with the same three failures:
  - "What depends on PART-0004?": the model calls for outgoing facts and
    claims PART-0004's own dependencies. The claims are true and verified, so
    they are shown, but they answer the opposite question (F-17).
  - "Is FSE-001 a Person?": the model labels the R3 type fact as stated and
    cites the wrong evidence IDs, so every claim is withheld and the answer is
    "I don't know." The recorded FSE-001 run shows the same outcome.
  - The same question through `POST /agent` exceeds the 60 s limit (504): the
    model writes a plan with about 15 claims.
- **Cause:** Producing a typed plan with correct citations is harder for a 7B
  model than writing prose. The verifier rejects the wrong citations, as it
  should.
- **Tried:** one prompt change (cap the number of claims, an example for
  "what depends on X", cite the item that states the fact). It made the suite
  worse (4 of 8) and was reverted; the results above are from the committed
  prompt.
- **Remediation:** Mission 05: resolve question entities and the asked
  direction before the model runs (F-17), and consider letting the verifier
  assign citations from the ledger instead of the model (a design change to
  ADR 0007, which today rejects a wrong citation). Re-measure on this suite
  and the live dev run.
- **Status (Mission 05A): resolved for the suite, not for the model.** 8 of
  8 in four runs (offline and Snowflake, twice each) with the unchanged
  tests. All eight questions are now answered by deterministic routes, so
  the suite passes without a model call and no longer tests the model.
  Verifier-assigned citations were built as an opt-in policy and measured on
  136 recorded model claims: it would turn 12 rejected claims into supported
  ones, 10 of them off the question, so it stays off (ADR 0008). On the
  Mission 05A regression suite the 3 questions left to the model fail (RG-17,
  RG-18, RG-20).
- **Status (Mission 05):** RG-17, RG-18 and RG-20 are answered by typed
  composed graph queries; the regression suite (now 25 questions) passes 25
  of 25 in three runs without a model call. The 8 live tests pass, all
  routed.

## F-20: The Mission 05A retrieval protocol used annotations at query time

- **Severity:** Low; affects reported numbers, not answers.
- **Evidence:** `evaluation/reliability.py` `retrieval()` excluded superseded
  documents when the *annotated* intent was INT-06 or INT-08, and reported
  "at least one relevant document in the top k" as recall@k.
- **Remediation (Mission 05):** `retrieval_experiment.py` reports a
  `runtime` protocol, which reads only the question's wording, as primary,
  and keeps `m05a`, which reproduces the old numbers exactly. Hit@k and
  recall@k are reported separately.
- **Status:** resolved.

## F-21: The model's search query drops what graph ranking reads

- **Severity:** Low.
- **Evidence:** a live model-assisted question, "Is there an article about
  image ghosting on the MR-15?", led to a `search_knowledge` call with the
  query "image ghosting". The document-class and lineage mechanisms read
  words like "article" and document IDs, which were no longer in the query.
- **Remediation:** pass the parsed question to the tool alongside the
  model's query, or measure the gap first (Mission 06 or 08).
- **Status:** open, not measured.

## F-22: "ultrasound cart" read as the Cart caster part

- **Severity:** Low.
- **Evidence:** QC-00176; routed mismatch QC-00478 has the same cause.
- **Cause:** a part is matched through its modifier word ("cart" of Cart
  caster). The same structure reads "the CX-64 gantry is grinding" correctly
  as the Gantry bearing.
- **Tried:** treating a modifier-only match as unresolved: on dev it would
  remove 57 readings, 51 of them correct. Not adopted.
- **Status:** open.

## Open verification items

Carried from Mission 00 and assigned to missions:

| Item | Status | Assigned |
| --- | --- | --- |
| Live LLM suite (8 tests) | Mission 02: 8 passed. Mission 04: 5 passed, 3 failed (F-19). Missions 05A and 05: 8 passed, all routed | Each mission that changes the agent |
| Live Snowflake suite on v1 | Done 2026-12-23: 313 passed, 8 skipped (LLM) | done |
| Docker image and `docker compose up` | Not built | Mission 10 |
| Python dependency vulnerability scan | Not run (no audit tool installed) | Mission 10 |
| Concurrency and agent timeout behaviour | Not tested (F-08) | Mission 10 |
| Re-recording the FSE-001 agent example | Done in Mission 02 from a verified v1 API | done |
| API contract drift (`/ready` and other types are hand-written in `web/lib/api.ts`) | Open | Mission 10 |
| Source change after a successful verification goes unnoticed until restart | Open | Mission 10 |
| Loader connects as `ACCOUNTADMIN` with secondary roles `ALL` | Open | Mission 11 |
| Authentication and rate limiting for a hosted API | Open (F-11) | Mission 11 |
| Human review of the question-corpus packet (F-16) | Open; Mission 05 reported dev results without it and exported an 18-row batch (`data/questions/v1/review/batches/`) | Before held-out results |
| Relevance of verified answers (F-17) | Structural only (05A); not changed in Mission 05 | Open |
| Held-out scoring of the claim verifier | Not done; dev only | After F-16 |
