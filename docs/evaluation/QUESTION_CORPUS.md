# Question corpus (qc-v1)

A synthetic corpus of field-service questions about dataset v1, with answer
keys and frozen evaluation partitions. Everything in it is invented for
MedGraph. It does not reproduce, and is not modelled on, any organisation's
assistant logs, prompts or workflows.

Files live in `data/questions/v1/`. Code lives in `backend/src/medgraph/corpus/`.

```bash
cd backend
uv run python -m medgraph.corpus build      # regenerate the files
uv run python -m medgraph.corpus check      # 24 QC rules, plus byte-for-byte reproduction
uv run python -m medgraph.corpus report     # measurements behind CORPUS_QUALITY_REPORT.md
```

Related documents:
[ANNOTATION_GUIDELINES.md](ANNOTATION_GUIDELINES.md) (labels and their meaning),
[EVALUATION_PROTOCOL.md](EVALUATION_PROTOCOL.md) (splits, freeze, validation, future metrics),
[CORPUS_QUALITY_REPORT.md](CORPUS_QUALITY_REPORT.md) (measurements),
[ADR 0006](../adr/0006-rule-derived-question-corpus.md) (why rules, not a model).

## 1. Size

| Partition | Records | Purpose |
| --- | ---: | --- |
| demand | 480 | Synthetic demand log: skewed, with sessions and timestamps. For clustering and coverage work (Mission 06). |
| dev | 506 | Balanced development set. Use it freely for tuning. |
| heldout | 152 | Frozen. Measure on it; never tune on it. Public since the MVP release, so not blind ([protocol 1a](EVALUATION_PROTOCOL.md#1a-publication-status-of-bench-v1-2026-12-23)). |
| challenge | 55 | Frozen. Hard cases from test-side groups: partial answers, absences, ambiguity, missing components, symptom-to-document inference. |
| **total** | **1,193** | 1,003 distinct texts, 323 paraphrase groups, 97 leakage groups |

The brief's target was about 1,000 questions. The corpus has 1,003 distinct
texts, but the evaluation partitions hold 713 questions. The remaining
records are demand-log repeats. The generator stops adding wording to a need
when every remaining candidate is too similar to what it already chose
(trigram Jaccard above 0.72). Raising the count further would mean
near-duplicates or identifier swaps, which the brief rules out. Section 6
gives the pilot and the reasoning.

## 2. Files and record kinds

Questions and answer keys are separate files. A system under test receives
`questions.jsonl` only. `annotations.jsonl` is the answer key and is never
model input (rule QC-22 keeps answer-key fields out of question records).

| File | Kind | Written by |
| --- | --- | --- |
| `questions.jsonl` | QuestionRecord, one per line | build |
| `annotations.jsonl` | AnnotationRecord, one per question | build |
| `splits.jsonl` | SplitRecord, one per question | build |
| `corpus_manifest.json` | counts, dataset binding, fingerprints | build |
| `seed_audit.json` | where each Mission 01 question landed, distractors kept or dropped | build |
| `review/review_packet.jsonl` | 80 questions sampled for human review, verdict fields empty | build |
| `taxonomy.json` | intent taxonomy | hand-written input |
| `config.json` | sizes, split salt, demand window, thresholds | hand-written input |

Reading the files needs no code from this repository: they are JSON Lines
and JSON with sorted keys.

### QuestionRecord

| Field | Type | Allowed values and meaning |
| --- | --- | --- |
| `question_id` | string | `QC-NNNNN`, unique across the corpus |
| `text` | string | the question as asked; non-empty |
| `scenario_id` | string or null | a catalogue scenario `SC-01` to `SC-18` when the question is about a scenario's component; null otherwise |
| `paraphrase_group_id` | string | `PG-...`; one group per information need; every member shares one answer key |
| `session_id` | string or null | `SESS-NNNNN` for demand records; null for evaluation records |
| `asked_at` | string or null | ISO 8601 local time, no zone, inside the configured window; demand only |
| `dataset_version` | string | `v1` |
| `corpus_version` | string | `qc-v1` |
| `generation_method` | string | `seed_authored`, `seed_revised`, `frame_fill`, `hand_written` |
| `provenance` | object | `generator`, `need_kind`, `seed_id` (Mission 01 id or null), `frame_id` (for example `fix.L3`, or null), `model_calls` (always 0) |

### AnnotationRecord

| Field | Type | Allowed values and meaning |
| --- | --- | --- |
| `question_id` | string | references a QuestionRecord |
| `intent_id` | string | `INT-01` to `INT-12` from `taxonomy.json` |
| `secondary_intent_ids` | list of strings | further deliverables the text asks for; never the primary |
| `system_ids` | list | `SYS-...` the question is about |
| `component_ids` | list | `PART-...` the question is about (the subject, not the answer) |
| `difficulty` | string | `easy`, `medium`, `hard` |
| `reasoning_type` | string | `record_lookup`, `document_reading`, `multi_document`, `graph_traversal`, `inference`, `absence_check`, `clarification`, `scope_check` |
| `answerability` | string | see ANNOTATION_GUIDELINES section 3 |
| `required_evidence` | list of lists | evidence sets: every set is needed; any one reference inside a set suffices |
| `acceptable_evidence` | list | supporting or alternative evidence |
| `hard_negatives` | list of `{ref, reason}` | real records that look relevant and are not |
| `relevance` | object | evidence reference to grade 0 to 3 |
| `expected_structured_claims` | list | `{subject, predicate, object, evidence_reference, claim_type}` |
| `expected_response_behavior` | string | must agree with `answerability` |
| `reference_answer` | string | a short answer derived from the claims; for reading, not for string matching |
| `annotation_status` | string | `awaiting_review`, `reviewed`, `corrected` |
| `annotation_provenance` | object | per part (`answerability`, `evidence`, `claims`, `hard_negatives`): `independently_authored`, `deterministically_derived`, `automatically_proposed`, `human_reviewed`; plus `seed_id` when the question is a Mission 01 seed |

### SplitRecord

| Field | Type | Meaning |
| --- | --- | --- |
| `question_id` | string | references a QuestionRecord |
| `leakage_group_id` | string | `LG-...`; all questions that share evidence or subject |
| `split` | string | `demand`, `dev`, `heldout`, `challenge` |
| `benchmark_version` | string | `bench-v1` |

### Evidence references

| Form | Meaning | Resolves against |
| --- | --- | --- |
| `doc:KA-025` | a whole article or procedure | `KNOWLEDGE_ARTICLES`, `SERVICE_PROCEDURES` |
| `doc:KA-025#Resolution` | one labelled section (a passage) | the section labels in the body text |
| `rec:INC-0018` | a record of any table | every id column |
| `fact:PROC-005\|APPLIES_TO\|PART-0005` | an asserted relationship row | `ENTITY_RELATIONSHIPS` |
| `inf:PART-0004\|DEPENDS_ON\|PART-0001` | a triple the reasoner infers, with a proof | rule R1 output of `medgraph.graph.reasoner` |

Evidence is defined from the dataset alone, independently of any retrieval
system. The scenario catalogue is used to phrase questions about components
that are not recorded; it is never cited as evidence.

### Integrity rules

- `question_id` is unique in each file. Each question has exactly one
  annotation and one split row, and no file has rows for unknown questions
  (QC-02, QC-04).
- Every evidence reference, system id, component id and scenario id resolves
  in dataset v1 or the catalogue (QC-08, QC-13, QC-14).
- A paraphrase group has one answer key and sits inside one leakage group
  (QC-15, QC-16).
- A leakage group sits on one side: open (demand, dev) or test (heldout,
  challenge) (QC-16).
- The same normalised text never appears in two partitions or twice inside
  an evaluation partition. Demand may repeat text, as real logs do (QC-03).

### Versioning

- `corpus_version` names the question and annotation content (`qc-v1`).
- `benchmark_version` names the frozen evaluation partitions (`bench-v1`).
- `taxonomy_version` names the intent list (`intents-v1`).
- `protocol_version` names the evaluation rules (`medgraph-eval-protocol/1`).
- The corpus is bound to one dataset identity: `medgraph-synthetic-field-service`
  v1, seed 42, content fingerprint `44b905ca…`. The corpus manifest records it,
  and the dataset fingerprint is unchanged by this mission. A corpus validated
  against another dataset fails QC-18.

The corpus manifest is linked to the dataset identity but is a separate
record: the dataset manifest in `data/manifests/` does not mention questions.
The manifest holds no timestamps.

## 3. How the corpus is generated

1. **Needs.** `needs.py` walks dataset v1 and creates one information need
   per thing a user could ask. Examples: the fix for each recorded component;
   the likely cause, checks, procedures, dependencies and current article
   where any document exists; each superseded or revised article; one
   incident per component plus every system-level incident; open work
   orders; every system; missing identifiers; catalogue components that are
   not recorded; and hand-written ambiguous, out-of-scope, false-premise and
   superseded-only needs. There are 323 needs.
2. **Answer keys.** For each need the same code derives answerability,
   evidence, hard negatives and claims from the records and the reasoner
   output, by rule (ANNOTATION_GUIDELINES).
3. **Wording.** Frames in `lexicon.py` are filled with equipment references
   (model code, full model name, everyday noun, noun plus fictional site
   city) and either the catalogue symptom or a hand-written everyday
   description (64 entries, one per failure mode). All frames and
   descriptions were written by hand for this project.
4. **Selection.** Per need, the 24 seed questions come first. Then a greedy
   max-min step picks the candidate least similar to those already chosen
   (character trigram Jaccard), stopping at 0.72. A small penalty for frames
   used often elsewhere spreads frame use across needs. Exact duplicates of
   any earlier text are skipped.
5. **Sides.** Leakage groups are split by a salted SHA-256 order inside
   strata (component documented, revised series, undocumented, system,
   unrecorded component, missing entity, ambiguous, out of scope). Every
   fourth group goes to the test side. Two groups are pinned to the open side
   because the public static snapshot already answers one of their questions
   (`config.json`, `pinned_open_groups`).
6. **Partitions.** On the test side, each need keeps up to 3 variants:
   `challenge` for hard need kinds, otherwise `heldout`. On the open side,
   the first 2 variants (or all seeds) go to `dev` and the rest feed the
   demand log.
7. **Demand.** See section 5.
8. **Freeze.** The manifest records fingerprints (EVALUATION_PROTOCOL
   section 4).

No language model was used. No paid API was called. Reproducing the corpus
needs only this repository: `check` rebuilds in memory and compares bytes.
The clock is never read: timestamps come from `config.json`.

## 4. Linguistic variation and template artifacts

What the generator does against templated text:

- 85 distinct frames in the evaluation partitions, five registers (full
  question, terse label, lower-case chat, context prefix, everyday
  description), and five equipment-reference forms.
- Everyday symptom wording that avoids the catalogue's words, so lexical
  overlap with the article is not a given.
- Diversity selection inside each need (median within-group similarity 0.17).

What it does not fix, measured in the quality report:

- 276 of 713 evaluation texts share their identifier-masked form with another
  text ("Which component caused INC-…?"). Questions about identifiers are
  like that by nature. A system that learns the frame learns nothing about
  the answer, because the answer depends on the identifier.
- Frame wording is still recognisable. Mission 05 should report retrieval
  scores per wording form (`frame_id` letter: S catalogue symptom, L everyday,
  P component, I identifier) so that a gain that only holds on catalogue
  wording is visible.

## 5. Demand distribution

The demand log imitates a question log without copying one. It draws 480
records from open-side needs that have spare wording:

- **Skew.** Needs are ranked by a salted hash; weight is 1/rank (Zipf,
  exponent 1.0). The top 10 groups hold 42.9% of records; 55 groups are asked
  once.
- **Missing documentation.** Knowledge-gap and partial needs get twice the
  weight, so gaps show up in demand as they would when people ask about
  undocumented equipment.
- **Emerging topics.** A group is emerging when its first incident in the
  dataset is on or after 2026-10-01. Its needs are not asked before that date
  and get three times the weight after it (19 groups, 15 records).
- **Sessions.** A session has 1 to 3 questions; follow-ups come from the same
  leakage group 1 to 15 minutes later. 277 sessions.
- **Time.** 2026-06-01 to 2026-11-30 from `config.json`, drawn with
  `random.Random(42)`. No real dates of use, users or identities exist.
  Session ids are sequential.

Demand is kept apart from the evaluation partitions: it never contains
test-side groups, and it is not balanced, so it must not be used to report
accuracy.

## 6. Pilot

The first full run (before the fixes below) produced 1,204 records and 999
distinct texts. Inspection found:

1. Part names lowercased wrongly ("rf amplifier"): fixed with the catalogue's
   `lower_name`.
2. Identifier-only frames repeated across needs ("Upstream components for
   PART-0041 / PART-0044"): added the frame-use penalty and recorded `frame_id`.
3. Dependency questions listed answer parts as `component_ids`, so QC-20
   flagged seven cross-side pairs as being about the same part: `component_ids`
   now holds the subject only, and answer overlap across sides is measured
   separately (0 test questions share required evidence with the open side).
4. No revision-history question reached the held-out set: revised series got
   their own split stratum.
5. The public snapshot answers "Tell me about SYS-999", which would have put
   an answered question on the test side: such groups are pinned open, and a
   test checks it.
6. Revision notes for KA-008, KA-016, KA-019, KA-021 and KA-023 announce a
   change that the text does not contain: reference answers now say so
   (ENGINEERING_STATE F-15).
7. Hard negatives could repeat a reference: de-duplicated, and QC-10 checks
   for it.

## 7. Future Snowflake integration (not done)

The corpus is read from files. If it moves into Snowflake later:

- three tables mirroring the record kinds (`QUESTIONS`, `QUESTION_ANNOTATIONS`,
  `QUESTION_SPLITS`), with a `corpus_version` column, loaded by a separate
  loader;
- the expected corpus manifest stays in the repository, and a reconcile step
  verifies table fingerprints against it, as Mission 02 does for the dataset;
- annotations go in a schema the runtime role cannot read, so the API can
  never serve an answer key.

Nothing here was migrated, and Snowflake was not touched in Mission 03.
