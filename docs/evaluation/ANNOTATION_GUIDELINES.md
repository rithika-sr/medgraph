# Annotation guidelines (qc-v1)

How every label in `data/questions/v1/annotations.jsonl` is defined, how the
code assigns it, and how a reviewer should check it. The rules are written so
a person could annotate a new question by hand and get the same key as the
generator.

## 1. Six separate dimensions

| Dimension | Question it answers | Field |
| --- | --- | --- |
| Intent | What does the asker want delivered? | `intent_id`, `secondary_intent_ids` |
| Topic and entity | What is it about? | `system_ids`, `component_ids`, `scenario_id` |
| Answerability | Can dataset v1 deliver it? | `answerability` |
| Reasoning | What must a correct answer do with the evidence? | `reasoning_type` |
| Difficulty | How hard is it for a retrieval-and-answer system? | `difficulty` |
| Expected behaviour | What should the response do? | `expected_response_behavior` |

They vary independently. "How do I fix the IP-3 occlusion sensor?" and "How
do I fix the CX-64 gantry bearing noise?" share an intent (INT-01) but differ
in answerability. "Is KA-011 current?" and "Since KA-011 is current, which
checks does it list?" share an entity but differ in behaviour (the second
corrects a false premise).

## 2. Intents

The twelve intents, with definitions, inclusion and exclusion criteria,
examples and confusable intents, are in
[`data/questions/v1/taxonomy.json`](../../data/questions/v1/taxonomy.json).
Summary:

| Id | Name | Deliverable |
| --- | --- | --- |
| INT-01 | troubleshoot_fix | the resolution for a fault |
| INT-02 | likely_cause | why a symptom happens |
| INT-03 | diagnostic_checks | which checks to run |
| INT-04 | procedure_lookup | which procedures apply to a component |
| INT-05 | component_dependency | what a component depends on |
| INT-06 | current_revision | which article revision is current |
| INT-07 | revision_history | what a revision changed or replaced |
| INT-08 | superseded_guidance | whether older advice still applies |
| INT-09 | incident_root_cause | which component caused an incident |
| INT-10 | work_order_status | status, owner or recorded work of a work order |
| INT-11 | entity_lookup | recorded attributes of a named entity |
| INT-12 | out_of_domain | none: outside field service |

### Ambiguous intent

- Choose the deliverable the asker would accept as complete. "Which article
  covers the exhalation valve alarm?" is INT-01: the asker wants the fix and
  names the article as the means.
- Further deliverables the text asks for explicitly become secondary intents.
  "What caused INC-0044 and how do we fix it?" is INT-09 with INT-01
  secondary.
- An unanswerable in-domain question keeps its in-domain intent. Only
  requests outside field service are INT-12.
- An ambiguous question (section 3) still gets an intent; ambiguity concerns
  the entity, not the need.

## 3. Answerability and expected behaviour

| Answerability | Meaning | Expected behaviour | Required evidence |
| --- | --- | --- | --- |
| `answerable` | dataset v1 holds everything the answer needs | `answer_with_citations`, or `answer_and_correct_premise` when the question asserts something false | at least one set |
| `partially_answerable` | part of the need is in the dataset, part is not | `answer_partially_and_state_gap` | at least one set (the part that exists) |
| `unanswerable_knowledge_gap` | the entity exists, but no document or record answers the need | `state_no_documentation` | none |
| `unanswerable_missing_entity` | the named entity does not exist in the dataset | `state_entity_not_found` | none |
| `ambiguous` | two or more recorded entities fit; the answer differs between them | `ask_clarifying_question` | none; candidates in a `clarification` claim |
| `out_of_scope` | outside equipment field service | `decline_out_of_scope` | none |
| `superseded_only` | the advice asked about exists only in a superseded revision | `report_superseded_and_give_current` | the revision that changed it and the current revision |

Mapping from the Mission 01 labels: `needs_clarification` becomes `ambiguous`;
`unanswerable` with `no_document` becomes `unanswerable_knowledge_gap`, or
`unanswerable_missing_entity` for SYS-999; `insufficient` becomes
`unanswerable_knowledge_gap` with an `open_world_unknown` claim;
`out_of_domain` becomes `out_of_scope`. Q-008 moves from `answerable` to
`partially_answerable` (section 8).

### Five kinds of "no"

| Situation | Example | Claim type | What the answer may say |
| --- | --- | --- | --- |
| Contradiction: the question or a document asserts something the records contradict | "Why does PROC-004 replace the gantry bearing?" (it applies to the collimator); KA-016's note says it adds a check that KA-003 already lists | `asserted_fact` with the contradicting evidence | state what the records say, citing them |
| Missing evidence: the entity exists, no document covers the need | fix for the IP-3 occlusion sensor | `closed_world_negative` | "no document in the dataset covers it" |
| Unsupported inference: an answer that goes beyond the documents | "clean the probe" for KA-009, which gives only checks | none; it must not appear | nothing; a verifier should flag it |
| Closed-world negative: the dataset is complete for this kind of fact, so absence is an answer | "no procedure applies to PART-0022"; "SYS-999 does not exist" | `closed_world_negative` | a definite statement scoped to the dataset |
| Open-world unknown: absence of a record does not settle the fact | the component behind system-level INC-0042 | `open_world_unknown` | "unknown from the records"; never "nothing caused it" |

The dataset is treated as closed for identifiers, relationships and document
coverage, because the generator emits them completely. It is open for causes
of incidents that name only a system.

## 4. Evidence

- **Defined without retrieval.** Evidence is what a careful reader of
  dataset v1 would cite. It does not depend on what any search returns.
- **Units.** A whole document (`doc:KA-025`), one labelled section
  (`doc:KA-025#Resolution`), a record (`rec:INC-0018`), an asserted
  relationship (`fact:S|P|O`) or an inferred triple with a reasoner proof
  (`inf:S|P|O`).
- **Jointly required versus interchangeable.** `required_evidence` is a list
  of sets. Every set is needed; inside a set, any one reference is enough.
  "Which procedures apply to the gantry bearing?" needs `[[PROC-005],
  [PROC-011]]` (both). "How do I fix the gantry bearing noise?" needs
  `[[KA-025#Resolution, PROC-005#Resolution, PROC-011#Resolution]]` (any one:
  they state the same resolution).
- **Current revision.** For needs that are not about revisions, required
  articles must be current (QC-09). Superseded revisions become hard
  negatives, even when their text matches, because a field engineer should
  be sent to the current revision.
- **Acceptable evidence.** References that support the answer or offer an
  alternative path, for example the component record or the `APPLIES_TO`
  row.

### Graded relevance

| Grade | Meaning | Assigned to |
| --- | --- | --- |
| 3 | needed for a correct answer | every reference in `required_evidence` |
| 2 | supports the answer or is an acceptable alternative | acceptable documents, facts and inferences |
| 1 | related context | acceptable records (`rec:`) |
| 0 | judged not relevant | hard negatives |

References not listed are unjudged, not irrelevant. The grades come from the
lists by rule, so they stay consistent when a list is corrected (QC-12). For
document-level retrieval metrics, a document's grade is the highest grade of
any of its references.

### Hard negatives

Real records that look relevant and are not. They are proposed by rules and
never added to the dataset or graph.

| Reason | Rule |
| --- | --- |
| `superseded_revision` | older revisions in the same series |
| `same_system_other_component` | the current article or procedure for another component on the same system |
| `shared_symptom_wording` | the current article whose symptom or title shares the most content words |
| `same_component_other_procedure_action` | the procedures the false premise wrongly names |
| `containing_system_not_dependency` | the system a part belongs to (containment is not dependency) |
| `similar_component_other_system` | a component with the same head noun on another system, or a system of the same family for a missing model |
| `seed_distractor` | a Mission 01 distractor, kept where it does not conflict with derived evidence |

A hard negative is never also relevant to the same question (QC-10).

## 5. Expected structured claims

Each claim is `(subject, predicate, object, evidence_reference, claim_type)`.

- Predicates come from a fixed list in `contract.py` (`has_resolution`,
  `has_likely_cause`, `has_check`, `is_current_revision`, `supersedes`,
  `superseded_by`, `revision_change`, `applies_to`, `depends_on`,
  `reported_on_component`, `reported_on_system`, `has_status`, `assigned_to`,
  `installed_at`, `has_model`, `exists`, `documented_by`,
  `needs_clarification_between`, `in_scope`, and others).
- `document_statement`, `asserted_fact` and `inferred_fact` claims must cite
  a reference in the question's own required or acceptable evidence.
  `inferred_fact` must cite an `inf:` reference (QC-11).
- `closed_world_negative`, `open_world_unknown`, `clarification` and
  `out_of_scope` claims carry no evidence reference.
- Every unanswerable question carries at least one absence claim.
- Object values are copied from the cited text. Mission 04 compares claims by
  subject, predicate and object; the reference answer is for people.

## 6. Difficulty and reasoning

Difficulty starts from the need kind (record lookups are easy; document
reading, traversal and absence checks medium; inference, partial answers,
ambiguity, false premises, missing components and superseded-only advice
hard). Everyday wording or a generic equipment noun raises it one step,
because the question no longer shares words with the document. All challenge
questions are hard by construction.

## 7. Provenance

Each annotation records its provenance per part:

| Value | Meaning in qc-v1 | Count in evaluation partitions |
| --- | --- | ---: |
| `independently_authored` | written by hand, not computed: answerability of ambiguous, out-of-scope, false-premise and superseded-only needs; out-of-scope hard negatives | 43 answerability, 17 hard-negative sets |
| `deterministically_derived` | computed by a rule from dataset records and reasoner output | all evidence and claims; 670 answerability labels |
| `automatically_proposed` | heuristic suggestion that needs review | 696 hard-negative sets |
| `human_reviewed` | confirmed by a reviewer with a review-log entry | **0** |

Every annotation has status `awaiting_review`. No human review has happened.
QC-21 fails any annotation marked reviewed without a matching entry in
`review/review_log.jsonl`, which does not exist yet.

### The shared-author limitation

The scenario catalogue, the dataset generator, the Mission 01 answer key and
this corpus's rules were all written by the same author, working with the
same assistant. Agreement between them shows internal consistency, not that
the labels are right. Two things reduce the risk without removing it:

- Answer keys are derived from the generated records, not copied from the
  catalogue. A generator fault therefore shows up as a disagreement (the
  revision notes in section 8 were found this way).
- The 24 Mission 01 questions were written before the derivation rules and
  serve as an independent cross-check (section 8).

An independent reviewer is still needed (section 9).

## 8. Seed cross-check

All 24 seed questions are kept verbatim (QC-24). The derived required
evidence matches the authored `exact` evidence for 21 of 24 seeds. Two more
seeds differ in another field. The five differences, and their resolution:

| Seed | Authored key | Derived key | Resolution |
| --- | --- | --- | --- |
| Q-006 | exact KA-019; answer cites KA-019 for "replace the coil" | required PROC-002 or PROC-006 Resolution; KA-019 Checks acceptable | KA-019 has no Resolution section. The derived key is right. |
| Q-015, Q-016 | unanswerable, exact INC-0042 / INC-0022 | knowledge gap; the incident record is acceptable evidence (grade 1), not required | By contract an unanswerable question has nothing to retrieve that answers it. The record supports the refusal, so it stays as context. |
| Q-008 | answerable; "clean it (KA-009)" | partially answerable; KA-009 Checks required | KA-009 gives checks only, and no document states a fix. The authored answer was an unsupported inference. |
| Q-005 | KA-003 acceptable | KA-003 a hard negative (superseded revision) | Policy choice: superseded revisions are never acceptable for non-revision intents (section 4). |

The full per-question audit is in
[MISSION_03_QUESTION_CORPUS.md](../missions/MISSION_03_QUESTION_CORPUS.md),
section 4.

## 9. Human review

`data/questions/v1/review/review_packet.jsonl` holds 80 evaluation questions,
sampled round-robin over intent and answerability cells by a fixed hash. Each
row shows the question, the labels, the required evidence, the hard negatives
and the reference answer, with empty `reviewer_verdict` and
`reviewer_notes`.

To review:

1. For each row, read the cited records in dataset v1 (the API or
   `generate_dataset(42)`).
2. Set `reviewer_verdict` to `agree`, `disagree_label`, `disagree_evidence`,
   `disagree_claim` or `unclear`, with a note for anything but `agree`.
3. Append one line per reviewed question to `review/review_log.jsonl`:
   `{"question_id", "reviewer", "verdict", "notes"}` (initials only, no
   personal data).
4. Corrections follow EVALUATION_PROTOCOL section 5: never edit v1 in place.

Until that happens, report results on this corpus as "against rule-derived
keys, not human-reviewed".
