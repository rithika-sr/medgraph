# Corpus quality report (qc-v1, bench-v1)

Measured with `uv run python -m medgraph.corpus report` on 2026-12-23
against the files committed in Mission 03. All numbers are counts or simple
statistics over a synthetic corpus. They describe the corpus; they do not
show that it represents real demand, and no significance claim is made.

Benchmark fingerprint `58d30afa617fa96a74f5ce17473bd6b032929e06c993caf2e5feeca7035d2eeb`,
bound to dataset v1 (content fingerprint `44b905ca…`).

## 1. Counts

| Measure | Value |
| --- | ---: |
| Records | 1,193 |
| dev / heldout / challenge / demand | 506 / 152 / 55 / 480 |
| Distinct texts (normalised) | 1,003 |
| Repeated texts inside demand (records beyond the first) | 190 |
| Exact duplicate texts across partitions | 0 |
| Paraphrase groups (information needs) | 323 |
| Leakage groups, open / test | 73 / 24 |
| Mission 01 seed questions retained | 24 of 24 |
| Validation violations (QC-01 to QC-24) | 0 |
| Invalid evidence references (QC-08) | 0 |
| Reproduction from source | byte-identical |
| Language-model calls | 0 |
| Annotations human-reviewed | 0 (all `awaiting_review`) |

## 2. Distributions

"Balanced" for dev, heldout and challenge means one to three wordings per
need, with no popularity skew. It does not mean equal counts per intent:
some intents have few possible needs in dataset v1. There is one
superseded-only need, because only one series removes advice (KA-014). There
are seven revision-history needs, one per revised article. Challenge holds
only hard need kinds, so its intent mix differs on purpose.

### Intent

|  | dev | heldout | challenge | demand |
| --- | ---: | ---: | ---: | ---: |
| `INT-01 troubleshoot_fix` | 108 | 30 | 22 | 119 |
| `INT-02 likely_cause` | 28 | 12 | 0 | 15 |
| `INT-03 diagnostic_checks` | 34 | 6 | 9 | 28 |
| `INT-04 procedure_lookup` | 56 | 21 | 0 | 36 |
| `INT-05 component_dependency` | 32 | 15 | 0 | 17 |
| `INT-06 current_revision` | 58 | 21 | 0 | 28 |
| `INT-07 revision_history` | 12 | 3 | 0 | 4 |
| `INT-08 superseded_guidance` | 2 | 0 | 0 | 1 |
| `INT-09 incident_root_cause` | 110 | 18 | 21 | 105 |
| `INT-10 work_order_status` | 26 | 9 | 3 | 11 |
| `INT-11 entity_lookup` | 28 | 12 | 0 | 113 |
| `INT-12 out_of_domain` | 12 | 5 | 0 | 3 |

### Answerability

|  | dev | heldout | challenge | demand |
| --- | ---: | ---: | ---: | ---: |
| `ambiguous` | 10 | 0 | 4 | 29 |
| `answerable` | 304 | 105 | 6 | 204 |
| `out_of_scope` | 12 | 5 | 0 | 3 |
| `partially_answerable` | 42 | 0 | 12 | 27 |
| `superseded_only` | 2 | 0 | 0 | 1 |
| `unanswerable_knowledge_gap` | 92 | 36 | 18 | 133 |
| `unanswerable_missing_entity` | 44 | 6 | 15 | 83 |

### Expected behaviour

|  | dev | heldout | challenge | demand |
| --- | ---: | ---: | ---: | ---: |
| `answer_and_correct_premise` | 10 | 0 | 0 | 0 |
| `answer_partially_and_state_gap` | 42 | 0 | 12 | 27 |
| `answer_with_citations` | 294 | 105 | 6 | 204 |
| `ask_clarifying_question` | 10 | 0 | 4 | 29 |
| `decline_out_of_scope` | 12 | 5 | 0 | 3 |
| `report_superseded_and_give_current` | 2 | 0 | 0 | 1 |
| `state_entity_not_found` | 44 | 6 | 15 | 83 |
| `state_no_documentation` | 92 | 36 | 18 | 133 |

### Reasoning type

|  | dev | heldout | challenge | demand |
| --- | ---: | ---: | ---: | ---: |
| `absence_check` | 136 | 42 | 33 | 216 |
| `clarification` | 10 | 0 | 4 | 29 |
| `document_reading` | 100 | 33 | 3 | 58 |
| `graph_traversal` | 72 | 21 | 0 | 29 |
| `inference` | 28 | 6 | 6 | 10 |
| `multi_document` | 52 | 9 | 6 | 30 |
| `record_lookup` | 96 | 36 | 3 | 105 |
| `scope_check` | 12 | 5 | 0 | 3 |

### Difficulty

|  | dev | heldout | challenge | demand |
| --- | ---: | ---: | ---: | ---: |
| `easy` | 127 | 50 | 0 | 165 |
| `hard` | 213 | 42 | 55 | 224 |
| `medium` | 166 | 60 | 0 | 91 |

### Generation method

|  | dev | heldout | challenge | demand |
| --- | ---: | ---: | ---: | ---: |
| `frame_fill` | 457 | 144 | 50 | 447 |
| `hand_written` | 30 | 4 | 4 | 33 |
| `seed_authored` | 19 | 4 | 1 | 0 |

### Evidence and hard negatives

| | dev | heldout | challenge | demand |
| --- | ---: | ---: | ---: | ---: |
| questions | 506 | 152 | 55 | 480 |
| with required evidence | 348 | 105 | 18 | 232 |
| required sets per answerable, partial or superseded-only question (mean) | 1.28 | 1.23 | 1.33 | 1.15 |
| required references at section level | 174 | 39 | 9 | 93 |
| with at least one hard negative | 360 | 108 | 36 | 315 |
| required `doc:` references | 260 | 66 | 9 | 130 |
| required `fact:` references | 66 | 24 | 0 | 25 |
| required `inf:` references | 14 | 6 | 0 | 5 |
| required `rec:` references | 132 | 33 | 15 | 124 |
| hard negatives `containing_system_not_dependency` | 30 | 15 | 0 | 17 |
| hard negatives `same_component_other_procedure_action` | 4 | 0 | 0 | 0 |
| hard negatives `same_system_other_component` | 298 | 81 | 33 | 211 |
| hard negatives `seed_distractor` | 26 | 9 | 0 | 26 |
| hard negatives `shared_symptom_wording` | 48 | 15 | 3 | 34 |
| hard negatives `similar_component_other_system` | 24 | 0 | 9 | 78 |
| hard negatives `superseded_revision` | 82 | 15 | 3 | 52 |

### Words per question

| | dev | heldout | challenge | demand |
| --- | ---: | ---: | ---: | ---: |
| min | 3 | 3 | 4 | 3 |
| median | 9.0 | 9.5 | 10 | 8.0 |
| max | 23 | 20 | 23 | 22 |

Systems named by evaluation questions (a question can name more than one):
SYS-001 112, SYS-002 74, SYS-003 79, SYS-004 52, SYS-005 104, SYS-006 68,
SYS-007 76, SYS-008 91. 77 evaluation questions name no system (out of scope,
missing identifiers, work orders, article status).

Wording form in evaluation partitions, by frame letter: identifier (I) 315,
component named (P) 195, everyday description (L) 75, catalogue symptom (S) 66,
hand-written or seed 62.

Expected claims in evaluation partitions, by type: asserted_fact 468,
document_statement 251, closed_world_negative 240, open_world_unknown 25,
inferred_fact 20, out_of_scope 17, clarification 14.

## 3. Duplicates, near-duplicates and leakage

Similarity is character-trigram Jaccard on normalised text.

| Measure | Value |
| --- | ---: |
| Paraphrase groups crossing the open/test boundary | 0 |
| Leakage groups on both sides | 0 |
| Cross-side pairs at similarity ≥ 0.70 / ≥ 0.85 / ≥ 0.95 | 1,018 / 377 / 0 |
| Highest cross-side similarity | 0.93 |
| Cross-side pairs ≥ 0.85 about the same entities (QC-20) | 0 |
| Test-side questions with required evidence | 123 |
| ... of which share a required reference with any open-side question | 0 |
| Within-paraphrase-group similarity, median / max (457 pairs) | 0.172 / 0.489 |
| Evaluation texts sharing an identifier-masked form with another | 276 of 713 |
| Distinct frames in evaluation partitions | 85 |

The 377 cross-side pairs at 0.85 or more are frame twins with different
identifiers, for example "Upstream components for PART-0030, including
indirect ones?" (dev) and "... PART-0040 ..." (heldout). They ask about
different subjects and have disjoint required evidence. They are a template
artifact, not answer leakage. Most-used frames in evaluation partitions:
incident.I4 35, incident.I3 25, incident_fix.I3 23, missing_part.P4 19,
procedure.I2 18, current.P3 17, missing_part.P3 17.

## 4. Hard-negative coverage

Hard negatives per partition are in the evidence table above. Questions
with at least one hard negative: dev 360 of 506, heldout 108 of 152,
challenge 36 of 55, demand 315 of 480. Questions without one are mostly
out-of-scope, missing identifiers, work orders and ambiguous questions, where
no record is a plausible near miss. All hard negatives are real dataset
records. 696 of 713 evaluation hard-negative sets are `automatically_proposed`
and need review.

## 5. Demand log

| Measure | Value |
| --- | ---: |
| Records / sessions | 480 / 277 |
| Sessions of 1 / 2 / 3 questions | 123 / 105 / 49 |
| Paraphrase groups asked | 141 |
| Share of records in the 10 most-asked groups | 42.9% |
| Groups asked once | 55 |
| Window | 2026-06-01T07:52:54 to 2026-11-30T09:09:44 |
| Records per month, Jun to Nov | 83, 89, 73, 80, 82, 73 |
| Emerging groups / records | 19 / 15 (first on 2026-10-05) |
| Knowledge-gap or partial records | 160 (133 + 27) |

Of the 19 emerging groups, 15 records were drawn: most emerging groups were
never asked in the two months they were eligible. That is the long tail
working as configured, not a fault, but Mission 06 will need more demand
records, or a higher emerging weight, to measure detection delay.

## 6. Examples

One question per partition and answerability class, chosen by a fixed hash.

| Partition | Question | Answerability | Required evidence | Reference answer |
| --- | --- | --- | --- | --- |
| demand | Tell me about CT Scanner Model CX-80. | unanswerable_missing_entity | none | CT Scanner Model CX-80 does not exist in the dataset. |
| demand | Diagnostic steps for "dialysate temperature too low" on the DS-7? | answerable | doc:PROC-010#Checks | Run the heater test; Check the temperature sensor reading (PROC-010). |
| demand | the heater won't warm up, how do i fix it | ambiguous | none | Ask which device is meant: Humidifier heater plate on Ventilator Model VT-2 (PART-0028); Dialysate heater on Dialysis System Model DS-7 (PART-0038). |
| demand | WO-0045: what was actually done on site? | partially_answerable | rec:WO-0045 | WO-0045 is closed and addresses INC-0028; the dataset records no repair details for it. |
| demand | Which component caused INC-0036? | unanswerable_knowledge_gap | none | Unknown. INC-0036 names only SYS-004 (Infusion Pump Model IP-3) and no document links its symptom to a component. |
| demand | Is the interim speed limit for the gantry bearing still the recommended workaround? | superseded_only | doc:KA-014#Revision note; doc:KA-025#Resolution | No. The interim workaround appears only in KA-001; KA-014 removed it, and the current revision KA-025 says: Replace the bearing and repeat the rotation test. |
| demand | How much heparin do patients usually get on dialysis? | out_of_scope | none | Outside equipment field service; the dataset holds no such information. |
| dev | Differences between KA-008 and the revision before it? | answerable | doc:KA-008#Revision note | KA-008 supersedes KA-001. Its revision note: Revision 2 adds a rotation log review before the bearing is replaced. The other sections of KA-001 and KA-008 are identical, so the text does not show the change the note announces. |
| dev | Door open alarm with the door closed on the IP-3. Fix? | unanswerable_knowledge_gap | none | No article or procedure in the dataset documents the door latch assembly on the Infusion Pump Model IP-3. |
| dev | What does a low SpO2 reading mean for the patient clinically? | out_of_scope | none | Outside equipment field service; the dataset holds no such information. |
| dev | For INC-0003, which part was it and what is the repair? | partially_answerable | rec:INC-0003 | INC-0003 is recorded against PART-0036 (Sensor interface board). No article or procedure in the dataset documents the sensor interface board on the Dialysis System Model DS-7. |
| dev | What is the fix for the gradient coil on the MR-15? | unanswerable_missing_entity | none | The dataset records no gradient coil on SYS-002 (MRI System Model MR-15), so there is no guidance for it. |
| dev | The table won't move smoothly. What do I do? | ambiguous | none | Ask which device is meant: Patient table motor on CT Scanner Model CX-64 (PART-0006); Table drive belt on MRI System Model MR-15 (PART-0009). |
| dev | do we still cap gantry rotation speed on the CX-64 until the bearing gets replaced | superseded_only | doc:KA-014#Revision note; doc:KA-025#Resolution | No. The interim workaround appears only in KA-001; KA-014 removed it, and the current revision KA-025 says: Replace the bearing and repeat the rotation test. |
| heldout | Tell me about INC-0077. | unanswerable_missing_entity | none | INC-0077 does not exist in the dataset. |
| heldout | The ventilator shows an oxygen percentage that wanders. What should I do? | answerable | doc:KA-021#Resolution | Replace the oxygen cell if calibration fails (KA-021). |
| heldout | How do I repair the touchscreen controller on the ventilator at Quillbrook? | unanswerable_knowledge_gap | none | No article or procedure in the dataset documents the touchscreen controller on the Ventilator Model VT-2. |
| heldout | Budget estimate for replacing the CT tube? | out_of_scope | none | Outside equipment field service; the dataset holds no such information. |
| challenge | sensor fault, what is the fix | ambiguous | none | Ask which device is meant: Occlusion sensor on Infusion Pump Model IP-3 (PART-0022); Sensor interface board on Dialysis System Model DS-7 (PART-0036); Conductivity sensor on Dialysis System Model DS-7 (PART-0040). |
| challenge | How do I repair the high-voltage generator on our CT? | unanswerable_missing_entity | none | The dataset records no high-voltage generator on SYS-001 (CT Scanner Model CX-64), so there is no guidance for it. |
| challenge | Incident INC-0024 was logged as "Turbine overheating: Ventilator Model VT-2". Which component is to blame? | unanswerable_knowledge_gap | none | Unknown. INC-0024 names only SYS-005 (Ventilator Model VT-2) and no document links its symptom to a component. |
| challenge | WO-0023: what was actually done on site? | partially_answerable | rec:WO-0023 | WO-0023 is closed and addresses INC-0015; the dataset records no repair details for it. |
| challenge | Incident INC-0015 was logged as "Oxygen concentration drift: Ventilator Model VT-2". Which component is to blame? | answerable | rec:INC-0015; doc:KA-021#Likely cause | The incident names only SYS-005. KA-021 matches its symptom and gives the likely cause: An oxygen cell near the end of its life (PART-0025). |

## 7. Known weaknesses

- **No human review.** Every label is rule-derived or hand-written by the
  same author who wrote the catalogue (ANNOTATION_GUIDELINES section 7).
- **Template artifacts.** 39% of evaluation texts share a masked form with
  another. Report results per wording form.
- **Thin classes.** superseded_only has 3 records, ambiguous 14 evaluation
  records, out_of_scope 17. Rates on these are anecdotes, not measurements.
- **Held-out has no partial, ambiguous or superseded-only questions.** By
  design these need kinds go to challenge on the test side; read heldout and
  challenge together for full coverage.
- **No false premise on the test side.** The five false-premise needs belong
  to groups that the split put on the open side (one is pinned there), so
  all 10 such questions are in dev. Premise correction cannot be measured
  on bench-v1's test side.
- **Revision notes contradict content** for five articles (F-15). The
  revision-history answer keys state the contradiction; a system that
  repeats the note without the caveat is not penalised by claims alone.
- **Lexicon coverage.** One everyday description per failure mode. A second
  author would add wording this corpus lacks.
