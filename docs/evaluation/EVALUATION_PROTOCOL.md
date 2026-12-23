# Evaluation protocol (medgraph-eval-protocol/1)

Rules for using the question corpus `qc-v1` and the frozen benchmark
`bench-v1`. The corpus itself is described in
[QUESTION_CORPUS.md](QUESTION_CORPUS.md); labels in
[ANNOTATION_GUIDELINES.md](ANNOTATION_GUIDELINES.md).

## 1. Partitions and what each may be used for

| Partition | Side | Records | Allowed | Not allowed |
| --- | --- | ---: | --- | --- |
| demand | open | 480 | clustering, canonical questions, coverage and gap analysis (Mission 06) | reporting accuracy: it is skewed on purpose |
| dev | open | 506 | any development: prompt changes, thresholds, retrieval tuning, error analysis | nothing |
| heldout | test | 152 | final measurement of a configuration fixed in advance | tuning, prompt iteration, threshold search, reading items to fix failures |
| challenge | test | 55 | final measurement of hard cases, reported separately | the same as heldout |

Rules for the test side:

1. Fix the configuration on dev and record it (commit or config hash) before
   the first run on heldout or challenge.
2. Report heldout and challenge separately, with the benchmark fingerprint
   and the commit.
3. If a result on the test side leads to a change, the next report on the
   test side must say so; after two such rounds, the test side is spent and a
   new benchmark version is needed.
4. Held-out does not mean secret. The repository is public and the files can
   be read; the protocol depends on not tuning against them.
5. Answer keys are never served at runtime. The API, the agent and the static
   snapshot do not read `data/questions/` (tests
   `test_runtime_code_does_not_read_the_corpus` and
   `test_answer_keys_stay_out_of_the_static_snapshot`).

## 1a. Publication status of bench-v1 (2026-12-23)

With the MVP release, the owner approved publishing the repository history,
which contains the heldout and challenge questions and their annotations
(committed since Mission 03). From that release on:

- bench-v1 is a **public evaluation and regression artifact**. Its test side
  can still be scored under the rules above, but a result on it is not a
  blind evaluation and is never described as one.
- The annotations are rule-derived and `awaiting_review`. Independent human
  review (F-16, ROADMAP R-8) is still outstanding.
- A blind evaluation needs a new benchmark whose test side is generated and
  kept outside this repository, with its own fingerprint.
- History is kept as it is; nothing was rewritten to remove the files.

## 2. Leakage

**Leakage group.** All needs about one subject: one recorded component (with
its scenario, articles, procedures, incidents, dependency questions and false
premises about it), one system, one unrecorded catalogue component (with the
system-level incidents that point to it), one missing identifier, one
ambiguity or one out-of-scope topic. 97 groups: 73 open, 24 test.

**Regimes enforced:**

- Paraphrase: no paraphrase group crosses sides (QC-16).
- Scenario: a scenario's articles all document one component, so the whole
  scenario sits in that component's group.
- Entity (subject): every question about a component is in its group, and no
  near-duplicate text about the same entities crosses sides (QC-20).

**Measured, not enforced:**

- Answer overlap: 0 test-side questions share a required evidence reference
  with any open-side question.
- Dependency answers can name parts from other groups (PART-0006 and
  PART-0002 both depend on PART-0005). The question subjects differ; the
  shared answer part is visible in the graph to any system.
- Frame overlap: test and open questions share frames with different
  identifiers (377 cross-side pairs at trigram similarity 0.85 or more, none
  about the same entities).

**Split algorithm.** Strata: `part_documented`, `part_revised`,
`part_undocumented`, `system`, `unrecorded_component`, `missing_entity`,
`ambiguous`, `out_of_scope`. Inside each stratum, groups are sorted by
`sha256("medgraph-split/1|" + group_id)`; positions 1, 5, 9, … go to the test
side. Groups in `pinned_open_groups` are assigned first and skipped by the
rotation. The assignment depends only on group ids and the salt, so adding a
group to one stratum does not move groups in another.

**Seed families.** The 22 Mission 01 families each sit on one side (test
`test_seed_paraphrase_families_stay_on_one_side`).

## 3. Mission 01 questions

The 24 seeds are in the corpus verbatim, with their ids in
`provenance.seed_id`. 19 are in dev, 4 in heldout (Q-007, Q-009, Q-014,
Q-021) and 1 in challenge (Q-008). `data/ground_truth/v1/questions.json` is
unchanged; validation rule G-04 still checks it.

## 4. Freeze

`data/questions/v1/corpus_manifest.json` records, in canonical JSON (sorted
keys, no whitespace) hashed with SHA-256:

| Fingerprint | Covers |
| --- | --- |
| `partitions.<name>` | for each question in the partition, ordered by id: the question record (id, text, groups, version fields, provenance), its annotation (intent, answerability, evidence, graded relevance, hard negatives, claims, behaviour, provenance) and its split row |
| `questions`, `annotations`, `splits` | each whole file's rows, ordered by id |
| `taxonomy`, `config` | the two input files |
| `benchmark` | benchmark version, corpus version, protocol version, taxonomy fingerprint, dataset identity (id, version, seed, content fingerprint) and the three frozen partition fingerprints |

bench-v1 benchmark fingerprint:
`58d30afa617fa96a74f5ce17473bd6b032929e06c993caf2e5feeca7035d2eeb`.

No timestamp enters any fingerprint. QC-19 recomputes every fingerprint from
the files and fails on any difference, which catches an edited record, a
moved question and a wrong recorded fingerprint. `check` also rebuilds the
corpus from source and requires identical bytes, which catches a generator
change that was not followed by a new version.

## 5. Corrections

v1 is never edited in place once a result on it is reported.

1. Record the problem in `data/questions/CORRECTIONS.md` (question ids, what
   is wrong, the evidence).
2. Fix the generator or its inputs.
3. Copy the directory to `data/questions/v2/`, bump `corpus_version` and
   `benchmark_version` in its config, and build there. Corrected annotations
   get `annotation_status: corrected`.
4. Keep v1 and its manifest. Results always name the benchmark fingerprint
   they were measured on.
5. If only demand records change, bump `corpus_version` and keep
   `benchmark_version`; the frozen partition fingerprints must then be
   unchanged, and QC-19 confirms it.

Before any result is reported, the corpus is not yet "used", and the
generator may still change v1 as long as the manifest is rebuilt and the
change is recorded in the mission log. That is how the pilot fixes in
QUESTION_CORPUS section 6 were made.

## 6. Validation rules

`uv run python -m medgraph.corpus check` runs these and the reproduction
check. They reuse the `Violation` type from `medgraph.validation`. Each rule
has an invalid fixture in `backend/tests/corpus_fixtures.py` that makes it
fire.

| Rule | Checks | Fixture(s) |
| --- | --- | --- |
| QC-01 | record shape, field types, id formats | missing field |
| QC-02 | `question_id` unique in each file | duplicate ids |
| QC-03 | no text in two partitions or twice in an evaluation partition | duplicate text across partitions |
| QC-04 | one annotation and one split row per question; no orphans | orphan annotation |
| QC-05 | intents exist in the taxonomy | invalid intent |
| QC-06 | answerability, behaviour, difficulty, reasoning allowed and consistent | contradictory answerability |
| QC-07 | required evidence present exactly when answerability needs it | missing evidence; unanswerable with an answer |
| QC-08 | evidence references resolve in dataset v1 | unknown evidence |
| QC-09 | required articles current unless the intent is about revisions | wrong article version |
| QC-10 | hard negatives allowed, unique, never also relevant | hard negative also relevant; duplicate hard negative |
| QC-11 | claims well formed and cite the question's own evidence | claim outside evidence |
| QC-12 | graded relevance agrees with the evidence lists | relevance mismatch |
| QC-13 | scenario ids exist and match the cited articles | invalid scenario |
| QC-14 | system and component ids exist | unknown component |
| QC-15 | one answer key per paraphrase group | inconsistent paraphrase group |
| QC-16 | paraphrase groups inside one leakage group; groups on one side | paraphrase leakage |
| QC-17 | demand has sessions and in-window timestamps; evaluation has neither | demand without session; evaluation with timestamp |
| QC-18 | corpus bound to the dataset identity it is validated against | incompatible dataset version; record dataset version |
| QC-19 | frozen partitions and files match the manifest | modified frozen record; wrong benchmark fingerprint |
| QC-20 | no near-duplicate about the same entities across sides | near-duplicate across sides |
| QC-21 | provenance values allowed; nothing reviewed without a log entry | reviewed without log |
| QC-22 | question records hold no answer-key fields | answer key in question |
| QC-23 | split rows carry the benchmark version; sizes match the manifest | split benchmark version |
| QC-24 | all 24 seed questions retained | missing seed |

## 7. Future metrics (definitions only; nothing implemented)

Each metric names its denominator. All are reported per partition, per
answerability class and per wording form, with counts, not only rates.

### Retrieval (Mission 05)

| Metric | Definition | Denominator |
| --- | --- | --- |
| Recall@k | share of questions with every required set hit by at least one reference in the top k (document level) | questions with required evidence |
| Set recall@k | share of required sets hit in the top k | all required sets |
| MRR | mean of 1 / rank of the first required reference; 0 if absent in the top k | questions with required evidence |
| nDCG@k | graded relevance 0 to 3; unjudged documents count as 0 and are reported | questions with required evidence |
| Hard-negative rate@k | share of questions with a hard negative ranked above the first required reference | questions with required evidence and hard negatives |
| Superseded-above-current rate | share where a superseded revision ranks above the current one | questions whose hard negatives include a `superseded_revision` |

### Answers and refusals (Mission 04)

| Metric | Definition | Denominator |
| --- | --- | --- |
| Claim precision | supported claims among claims made | claims made by the system |
| Claim recall | expected claims matched by subject, predicate, object | expected claims of answerable and partial questions |
| Unsupported-claim rate | claims with no supporting evidence in the dataset | claims made |
| Behaviour accuracy | response behaviour equals `expected_response_behavior` | all evaluation questions |
| Refusal precision / recall | per refusal type (no documentation, not found, out of scope) | questions predicted / labelled with that type |
| Premise-correction rate | false premises corrected | questions with `answer_and_correct_premise` |
| Clarification rate | clarifying questions asked when needed, and not asked otherwise | ambiguous questions / non-ambiguous questions |

### Clustering and canonical questions (Mission 06)

| Metric | Definition | Denominator |
| --- | --- | --- |
| Purity and inverse purity | against paraphrase groups and, separately, intents | demand records |
| Adjusted Rand index | clusters against paraphrase groups | demand records |
| Canonical question hit | the canonical question's paraphrase group equals the cluster's majority group | clusters |

### Coverage and gaps (Mission 06)

| Metric | Definition | Denominator |
| --- | --- | --- |
| Demand coverage | demand records whose need is answerable or partial | demand records |
| Gap recall | knowledge-gap needs flagged as gaps by the system | knowledge-gap paraphrase groups in demand |
| Emerging detection delay | days from a group's first demand record to its detection | emerging groups |

No significance tests are defined yet. With 152 held-out questions, small
differences between systems will not be meaningful; Mission 05 should report
bootstrap intervals over paraphrase groups, not over questions.

## 8. Mission 05A reliability evaluation (implemented)

Code: `backend/src/medgraph/evaluation/reliability.py` and `live_run.py`.
Results: `docs/evaluation/reliability/`. Dev partition only; held-out and
challenge rows are not read.

| Metric | Definition | Denominator |
| --- | --- | --- |
| Component recall | annotated component and system IDs that the resolver returns, resolved or as an ambiguous candidate | annotated IDs over questions that have any |
| Exact component set | resolved equipment set equals the annotated set | questions with annotated components |
| Wrong resolved entity | a resolved equipment ID outside the annotated set | questions with annotated components |
| Missing entity flagged | some reference is unresolved or not found; reported with a second count of questions where a part or record not written in the question was resolved | `unanswerable_missing_entity` questions |
| Understanding read / agreement | a fixed pattern read the intent; read intent maps to the annotated intent | all dev questions / questions read |
| Retrieval recall@1/3/5, MRR | first required document in the top k of `search_knowledge`, unscoped and scoped to the annotated system | eligible document questions (stated in the results file) |
| Hard negative / older revision above first relevant | as in section 7 | the same |
| Routed behaviour match | a deterministic route's response status is acceptable for `expected_response_behavior` | questions routed |
| Answer-level relevance (rubric) | status acceptable and every named ID is the question's own (annotated IDs with relevance at least 1, or IDs in the question); `off_question` if any other ID is named; `no_answer` for abstentions | questions in the run |

Rules:

- Every live run records its configuration (`config`: commit at start,
  uncommitted source changes, model, temperature, step limit, deadline,
  citation policy, routing on or off, dataset fingerprints).
- Repeat runs are reported, including failed or worse runs. A run that
  straddled a code change is kept as evidence and not reported as a result.
- Rules or synonyms changed after looking at dev results are named as such;
  dev scores then overstate generalisation, and the pre-change results are
  kept beside the final ones.
- Labels are rule-derived and not human-reviewed (F-16). Every score says so.
- nDCG and bootstrap intervals are not computed yet.
