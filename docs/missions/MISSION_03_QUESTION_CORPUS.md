# Mission 03: Synthetic question corpus and frozen evaluation architecture

- Status: Complete locally. Not pushed, not deployed. Snowflake not touched.
- Date: 2026-12-23
- Starting commit: `5cff5b1`
- Depends on: Mission 01 (ground truth), Mission 02 (dataset identity)

All questions, sessions, sites and identifiers in this mission are synthetic.
MedGraph does not reproduce any organisation's assistant, logs, prompts or
workflows.

## 1. Verified before-state (2026-12-23, commit `5cff5b1`)

| Check | Result |
| --- | --- |
| `git status` | clean, 11 commits ahead of `origin/main` |
| `uv run pytest -q` (offline source) | 298 passed, 23 skipped |
| `uv run python -m medgraph.validation --seed 42` | 0 violations |
| `uv run python -m medgraph.manifest --check` | expected manifest up to date |
| Dataset identity | v1, seed 42, content `44b905ca…`, graph `0809864c…` |
| Question material | 24 questions in `data/ground_truth/v1/questions.json` (22 families, 7 intents, 3 answerability labels) |
| Evaluation code | `docs/evaluation/baseline/` scripts from Mission 00; no question corpus, splits or metrics |
| Snowflake | v1, live-verified in Mission 02 (313 passed, 8 skipped) |

## 2. Scope as defined in the roadmap, and reconciliation

ROADMAP.md, "03 Question corpus and frozen evaluation sets", matches the
brief in substance. Differences and how they were resolved:

| Roadmap | Brief | Done |
| --- | --- | --- |
| templates plus local-model paraphrases, reviewed once | prefer deterministic methods; reproduction needs no model call | frames plus a hand-written lexicon; no model used (ADR 0006) |
| `eval/v1/` | `data/questions/v1/` suggested | `data/questions/v1/` |
| development and held-out split | demand, dev, held-out, challenge | four partitions |
| families stay in one split | leakage groups, grouped deterministic splits | leakage groups contain the families; test enforces it |
| intents: symptom lookup, dependency, procedure, supersession, unanswerable | typed taxonomy with definitions | 12 intents; unanswerable is answerability, not intent |

No numbering conflict: Mission 03 is the corpus in both.

## 3. What was built

| Piece | Where |
| --- | --- |
| Data contract, allowed values, versions | `backend/src/medgraph/corpus/contract.py`, docs/evaluation/QUESTION_CORPUS.md |
| Intent taxonomy | `data/questions/v1/taxonomy.json` |
| Dataset index (records, sections, facts, R1 inferences) | `corpus/kb.py` |
| Hand-written wording | `corpus/lexicon.py` (frames, 64 everyday symptom descriptions, ambiguous, out-of-scope, false-premise texts) |
| Needs and answer keys | `corpus/needs.py` |
| Variants, splits, demand, manifest, review packet | `corpus/build.py` |
| 24 validation rules | `corpus/validate.py` |
| Measurements | `corpus/quality.py` |
| Command line | `python -m medgraph.corpus build / validate / check / report` |
| Tests and 28 invalid fixtures | `backend/tests/test_corpus.py`, `backend/tests/corpus_fixtures.py` |
| Docs | QUESTION_CORPUS, ANNOTATION_GUIDELINES, EVALUATION_PROTOCOL, CORPUS_QUALITY_REPORT, ADR 0006 |

## 4. Seed question audit

Each Mission 01 question was reviewed on its own. All 24 are retained
verbatim (QC-24); none was discarded. "Placed" is the corpus partition.
Improvements are in the derived answer key, not in the text.

| Seed | Need (paraphrase group) | Intent | Answerability | Placed | Findings and changes |
| --- | --- | --- | --- | --- | --- |
| Q-001 | PG-FIX-PART-0005 | troubleshoot → INT-01 | answerable | dev | Agrees. PROC-005 and PROC-011 state the same resolution, so they become interchangeable required evidence with KA-025, not merely acceptable. |
| Q-002 | PG-FIX-PART-0005 | troubleshoot → INT-01 | answerable | dev | Same need as Q-001 ("current fix"); one group, one key. Superseded revisions kept as hard negatives. |
| Q-003 | PG-SUP-KA-001 | version → INT-08 | superseded_only | dev | Agrees. Now its own answerability class, with KA-014's note and KA-025's resolution jointly required. |
| Q-004 | PG-LINEAGE-PART-0005 | version → INT-06 + INT-07 | answerable | dev | Agrees. Authored answer said KA-014 "supersedes KA-008 and KA-001": KA-014 supersedes KA-008 directly and KA-001 only by inference (R1). Reference answer now lists earlier revisions without that claim. |
| Q-005 | PG-CHECKS-PART-0002 | troubleshoot → INT-03 | answerable | dev | Intent corrected: the question asks what to check. KA-003 moves from acceptable to hard negative (superseded). |
| Q-006 | PG-FIX-PART-0011 | troubleshoot → INT-01 | answerable | dev | **Key corrected.** KA-019 has no Resolution section; the fix comes from PROC-002 or PROC-006. KA-019 Checks acceptable. |
| Q-007 | PG-CAUSE-PART-0033 | troubleshoot → INT-02 | answerable | heldout | Intent corrected: asks the likely cause. |
| Q-008 | PG-FIX-PART-0044 | troubleshoot → INT-01 | **partially_answerable** | challenge | **Key corrected.** "Clean it" is not in KA-009 or any procedure; KA-009 gives checks only. |
| Q-009 | PG-CHECKS-PART-0044 | troubleshoot → INT-03 | answerable | heldout | Intent corrected (checks). Same family as Q-008, same test side. |
| Q-010 | PG-FIX-PART-0038 | troubleshoot → INT-01 | answerable | dev | Agrees; PROC-010 added as interchangeable resolution source. |
| Q-011 | PG-PROC-PART-0005 | procedure_lookup → INT-04 | answerable | dev | Agrees; both procedures jointly required. |
| Q-012 | PG-PROC-PART-0022 | procedure_lookup → INT-04 | unanswerable_knowledge_gap | dev | Agrees; closed-world negative claim. Seed distractor PROC-007 kept. |
| Q-013 | PG-FIX-PART-0022 | troubleshoot → INT-01 | unanswerable_knowledge_gap | dev | Agrees; the incidents stay as context (grade 1). |
| Q-014 | PG-FIX-PART-0024 | troubleshoot → INT-01 | unanswerable_knowledge_gap | heldout | Asks "which article covers it"; the need is the fix (taxonomy rule on means and ends). |
| Q-015 | PG-INC-INC-0042 | root_cause → INT-09 | unanswerable_knowledge_gap | dev | INC-0042 moves from required to acceptable: nothing answers the need. Open-world unknown claim. Grouped with the unrecorded incubator heater. |
| Q-016 | PG-INC-INC-0022 | root_cause → INT-09 | unanswerable_knowledge_gap | dev | As Q-015, grouped with the unrecorded air-in-line detector. |
| Q-017 | PG-INC-INC-0018 | root_cause → INT-09 | answerable | dev | Agrees; INC-0018 and KA-010's Likely cause jointly required (symptom-to-document inference). |
| Q-018 | PG-AMB-BATTERY | troubleshoot → INT-01 | ambiguous | dev | Candidates derived from records: PART-0017, PART-0023. |
| Q-019 | PG-AMB-HEATER | troubleshoot → INT-01 | ambiguous | dev | Candidates PART-0028, PART-0038 (the incubator heater is not recorded). |
| Q-020 | PG-OOS-DOSING | out_of_domain → INT-12 | out_of_scope | dev | Agrees. Seed distractors KA-020, KA-007 kept as hard negatives. |
| Q-021 | PG-OOS-PRICING | out_of_domain → INT-12 | out_of_scope | heldout | Agrees. |
| Q-022 | PG-DEP-PART-0004 | dependency → INT-05 | answerable | dev (pinned) | Agrees; asserted fact and R1 inference jointly required. Pinned open: the public snapshot shows this question as an agent example. |
| Q-023 | PG-STATUS-KA-011 | version → INT-06 | answerable | dev | Agrees; the SUPERSEDES row and KA-023 jointly required. |
| Q-024 | PG-MISSING-SYS-999 | entity_lookup → INT-11 | unanswerable_missing_entity | dev (pinned) | Agrees. Pinned open: the public snapshot answers "Tell me about SYS-999". |

Independence: each seed is one need; seeds that share a family share a need
or a leakage group (Q-001 to Q-004 and Q-011 in LG-PART-0005; Q-008 and
Q-009 in LG-PART-0044; Q-012 and Q-013 in LG-PART-0022). Expected answers
are now structured claims; the authored text remains in
`data/ground_truth/v1/questions.json`, which is unchanged.

## 5. Results

| Measure | Value |
| --- | --- |
| Records | 1,193: dev 506, heldout 152, challenge 55, demand 480 |
| Distinct texts | 1,003 |
| Paraphrase groups / leakage groups | 323 / 97 (73 open, 24 test) |
| Evaluation questions by answerability | answerable 415, unanswerable_knowledge_gap 146, unanswerable_missing_entity 65, partially_answerable 54, out_of_scope 17, ambiguous 14, superseded_only 2 |
| Evaluation questions with required evidence | 471 of 713 |
| Evaluation questions with hard negatives | 504 of 713 |
| Cross-side paraphrase groups, shared required evidence, same-entity near-duplicates | 0, 0, 0 |
| bench-v1 benchmark fingerprint | `58d30afa617fa96a74f5ce17473bd6b032929e06c993caf2e5feeca7035d2eeb` |
| Validation | 0 violations; reproduction byte-identical |
| Human review | none; 80-question packet prepared |

The full measurements are in docs/evaluation/CORPUS_QUALITY_REPORT.md.

## 6. Verification (2026-12-23)

| Gate | Result |
| --- | --- |
| `uv run pytest -q` (offline) | 340 passed, 23 skipped (298 before; 42 new corpus tests) |
| `uv run python -m medgraph.corpus check` | 0 violations; reproduction identical |
| `uv run python -m medgraph.validation --seed 42` | 0 violations |
| `uv run python -m medgraph.manifest --check` | up to date; dataset v1 fingerprint unchanged |
| `npm run lint && npm run build` (web) | Pass (web not changed) |
| Invalid fixtures | 27 named fixtures plus a missing-field case; each fires its rule |

## 7. Preserved

Dataset v1 identity and fingerprints, reconciliation, source modes,
readiness, proofs, agent tool contracts, the static snapshot and the
synthetic-data notices are unchanged: no file under `backend/src/medgraph/`
outside `corpus/` was edited, and `web/` was not edited. Tests confirm that
the API, the agent and the snapshot builder do not read the corpus, and that
the public snapshot contains no corpus id and no test-side question.
Snowflake was not touched.

## 8. Findings

| Id | Finding | Severity | Assigned |
| --- | --- | --- | --- |
| F-15 | Revision notes for KA-008, KA-016, KA-019, KA-021 and KA-023 announce a change the text does not contain (the generator renders every revision from one failure mode) | Low (synthetic content; answer keys state it) | Mission 07 or a dataset v2; changing it now would change the v1 fingerprint |
| F-16 | No human review of any label; catalogue, generator, seeds and rules share one author | Medium for any reported score | Review packet ready; review before Mission 05 reports results |

## 9. Limitations

- Template artifacts (39% of evaluation texts share a masked form).
- Thin classes: superseded_only 3 records, ambiguous 14 in evaluation.
- No false premise on the test side; held-out has no partial or ambiguous
  questions (they are in challenge).
- One everyday description per failure mode.
- Demand is synthetic and makes no claim about real usage patterns.

## 10. Outstanding risks and assignments

| Risk | Mission |
| --- | --- |
| Claim-level grounding (F-03) | 04 |
| Labels not human-reviewed (F-16) | before 05 reports results |
| Live LLM suite not re-run against the Snowflake source after the reload | 10 (or the next Snowflake-authorized session) |
| Agent timeout does not cancel work; no concurrency bound (F-08) | 10 |
| Python dependency vulnerability scan | 10 |
| Docker image not built | 10 |
| Frontend unit, browser and accessibility tests (F-10) | 10 |
| API contract drift between FastAPI and `web/lib/api.ts` | 10 |
| Logging, request IDs, metrics (F-09) | 10 |
| Source change after verification not detected until restart | 10 |
| Authentication and rate limiting for any hosted API | 11 |
| Loader runs as `ACCOUNTADMIN` with secondary roles `ALL` | 11 |
| Revision notes contradict content (F-15) | 07 or dataset v2 |

## 11. Commits

Local on `main`, not pushed. Each was checked out alone in a clean worktree
and passed `uv run pytest` (298 passed for the first three, 340 for the last
two). From `7df7e9b` on, the corpus rebuilds byte for byte; from `5e1834c`
on, `corpus check` reports 0 violations.

| Commit | Message |
| --- | --- |
| `dd78967` | feat(corpus): question data contract, intent taxonomy and annotation guidelines |
| `5af0eba` | feat(corpus): derive information needs and answer keys from dataset v1 |
| `7df7e9b` | feat(corpus): grouped splits, demand log and frozen benchmark bench-v1 |
| `5e1834c` | test(corpus): 24 validation rules, invalid fixtures and corpus tests |
| `c61691b` | docs: Mission 03 corpus quality report, record and project state |

The brief suggested five commits in a slightly different order. Splits and
the freeze manifest are produced by one module (`build.py`) together with the
corpus files, so they share a commit. Validation is committed with its tests.

## 12. Next mission

Mission 04, claim-level verification and unanswerable handling, can now be
measured on dev, then on heldout and challenge, using the expected claims and
behaviours. It is not started.
