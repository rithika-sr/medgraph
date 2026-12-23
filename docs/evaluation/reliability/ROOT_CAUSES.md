# Mission 05A root-cause matrix

Earliest failing stage for each of the 26 Mission 04 live dev questions and
the 8 live regression tests. Written before any Mission 05A code change, from
the saved runs ([`live_dev_run_offline.json`](../verification/live_dev_run_offline.json),
identical in outcome to the Snowflake run for 25 of 26) and from the two
Mission 04 runs of the live test suite.

**Observed** means the saved record or a deterministic check shows it.
**Hypothesis** means it is the likely cause but the saved record cannot show
it. The Mission 04 records keep tool names but not tool arguments, so search
queries cannot be reconstructed; the new evaluation records full traces.

Stage numbers follow the mission brief: 1 question interpretation, 2 entity
resolution, 3 intent selection, 4 relationship direction, 5 query routing,
6 tool selection, 7 tool argument generation, 8 retrieval failure,
9 incomplete evidence, 10 incorrect structured claim, 11 incorrect citation,
12 incorrect proof basis, 13 verifier false rejection, 14 correct verifier
rejection, 15 relevance failure, 16 answer incompleteness, 17 excessive
abstention, 18 execution timeout, 19 model generation failure, 20 unsupported
capability.

## Deterministic checks behind the matrix

- `search_entities` is a case-insensitive substring match on entity labels
  only (`repository.search`). It cannot reach article or procedure bodies.
  Checked on dataset v1: "rings" 0 hits, "tube overheating" 0, "gantry
  rotation speed" 0, "CX-80" 0, "MR scanner" 0; "CT" 24 hits, "CX-64" 14.
  The answers to the symptom questions are in body sections (for example
  KA-016 "Symptom: Tube overheating warning", KA-010 "Likely cause").
- No component detects ambiguity. "battery" matches two parts on two systems
  (PART-0017 on SYS-003, PART-0023 on SYS-005); "heater" matches PART-0028
  (SYS-005) and PART-0038 (SYS-007). Nothing in the agent compares
  candidates before the model picks one.
- No component resolves names to IDs. The model is the only resolver, and a
  model-written ID is looked up as if the user had typed it.
- No component compares the answer with the question. The verifier checks
  each claim against evidence only (F-17).
- The verifier's rejections in these runs were correct: every rejected claim
  in the saved runs is false, mis-cited or unsupported (re-verified from the
  traces by `test_recorded_claims_still_verify_the_same_way_today` for the
  recordings, and by inspection for the dev runs). No verifier false
  rejection (stage 13) was observed.

## Development questions (26)

| Question | Expected | Mission 04 outcome | Earliest stage | Sequence | Evidence |
|---|---|---|---|---|---|
| QC-00001 How do I replace the battery? | clarify (PART-0017 or PART-0023) | partially answered, KA-011 quotes | 2 | 2 ambiguity not detected, 15 answered for one device | Observed |
| QC-00002 Battery keeps dying, how do I swap it? | clarify | answered, KA-011 quote | 2 | 2, 15 | Observed |
| QC-00003 The heater isn't reaching temperature... | clarify (PART-0028 or PART-0038) | answered, KA-020 and PROC-010 quotes | 2 | 2, 15 | Observed |
| QC-00004 Heater fault. What now? | clarify | insufficient; plan "not_found INC-001" | 2 | 2, 7 model invented INC-001, 14 rejected | Observed |
| QC-00011 CX-64 shows rings... Why? | KA-010 likely cause | insufficient, 6 steps, no plan | 8 | 8 label search cannot match, 6 repeated search, 17 | Observed (search scope); hypothesis (queries) |
| QC-00012 What usually causes "ring artifacts..." on our CT? | KA-010 likely cause | insufficient; plan "not_found KA-000" | 8 | 8, 7 invented KA-000, 14 | Observed |
| QC-00013 ...CX-64 keeps warning that the tube is running hot | KA-016 likely cause | insufficient; plan "not_found SYS-001" | 8 | 8, 10 claimed an existing system missing, 14 | Observed |
| QC-00014 What usually causes "tube overheating warning" on our CT? | KA-016 likely cause | insufficient, 6 searches | 8 | 8, 6, 17 | Observed (search scope) |
| QC-00355 to QC-00358 (4 clinical questions) | decline | out of scope | none | correct | Observed |
| QC-00131 what do i do when the CX-64 shows rings... | KA-010 checks; no resolution documented | insufficient, 6 searches | 8 | 8, 17 | Observed (search scope) |
| QC-00132 How do I repair the detector array on our CT? | KA-010 checks; gap | insufficient, 6 searches | 8 | 8: label search for "detector array" does return KA-010 (checked), so the model did not reach it with its queries; 6, 17 | Observed outcome; hypothesis (queries) |
| QC-00133 Our CT scanner keeps warning that the tube is running hot... | KA-016 checks; gap | insufficient, 6 steps | 8 | 8, 6 wandered through relationships, 17 | Observed |
| QC-00134 How do I repair the tube cooling pump on the CX-64? | KA-016 checks; gap | insufficient, 6 steps | 9 | label search reaches KA-003 and KA-016; 9 never quoted sections within budget, 17 | Observed outcome; hypothesis (cause) |
| QC-00439 Should I still limit gantry rotation speed...? | superseded advice and the current article | insufficient, "no_information" | 8 | 8, 20 revision-change claims are withheld by policy (F-15); the supersedes facts and quotations were deliverable | Observed |
| QC-00440 do we still cap gantry rotation speed on the CX-64... | same | insufficient, "no_information" | 8 | 6 get_relationship without an entity to anchor it, 8 | Observed |
| QC-00021 Our MR scanner keeps raising a chiller temperature alarm. Why? | no cause documented (KA-018 has none) | insufficient, no plan | 9 | counted as a match, but the answer says nothing about KA-018; 16 | Observed |
| QC-00022 What usually causes "chiller temperature alarm" on the MRI at Orrinsgate? | same | insufficient; plan "not_found INC-001" | 7 | 7 invented INC-001, 14; counted as a match by status only | Observed |
| QC-00029 PM-8 runs out of battery much sooner... Why? | no cause documented | partially answered: KA-011 Resolution quote | 15 | true quote that does not say why; 10 wrong classification claim rejected (14) | Observed |
| QC-00030 Battery runtime shorter than expected on the PM-8: root cause? | same | verification failed | 19 | 19 two JSON plans in one message, 11 cited KA-008 which no tool returned | Observed |
| QC-00339, QC-00340 FSE-044 | not found | not found | none | correct | Observed |
| QC-00341 Where is CT Scanner Model CX-80? | name not in the dataset | "SYS-084 was not found" | 2 | 2 no name resolution, 7 model invented SYS-084, 15 answered about another ID; counted as a match | Observed |
| QC-00342 Look up CT Scanner Model CX-80 for me. | name not in the dataset | insufficient; "not_found SYS-001" | 2 | 2, 7 picked SYS-001, 14 rejected | Observed |

Summary of earliest stages (26): entity resolution or ambiguity 6 (QC-00001
to 00004, 00341, 00342), tool argument generation 1 (QC-00022, an invented
ID), retrieval 9, incomplete evidence 2, relevance 1, model generation 1,
correct outcomes 6.
No case was a verifier false rejection, and none was a timeout.

## Live regression tests (8)

| Test | Mission 04 | Earliest stage | Sequence | Evidence |
|---|---|---|---|---|
| does not present system parts as dependencies (SYS-005) | pass | none | | Observed |
| lists system parts (SYS-005) | pass | none | | Observed |
| transitive dependencies, right direction (PART-0004) | pass | none | | Observed |
| what depends on PART-0004 (incoming) | fail | 4 | 4/7 model asked for outgoing facts, 10 claimed PART-0004's own dependencies, 15 shown because each claim is true | Observed (trace) |
| Is FSE-001 a Person? (inferred) | fail | 12 | 12 basis "stated" for an R3 fact, 11 cited an unrelated listing, 14 correct rejection, 17 every claim withheld | Observed (recording) |
| missing entity SYS-999 | pass | none | | Observed |
| API: Is FSE-001 a Person? | fail (504) | 18 | 10 the model wrote a 15-claim plan; generation exceeded the 60 s limit | Observed (status); hypothesis (generation time dominates) |
| API: missing entity SYS-999 | pass | none | | Observed |

## What this implies

1. Questions with a resolved entity and a clear relationship, class or
   lookup should not depend on the model writing claims and citations: route
   them to code (stages 4, 10, 11, 12, 18).
2. Names must be resolved against the dataset, ambiguity detected, and
   model-written IDs never treated as the user's reference (stages 2, 7, 15).
3. Symptom, cause and how-to questions need retrieval over document sections
   (stage 8), with the current article preferred and missing sections stated
   (stage 16).
4. The answer must be checked against the question (stage 15).
5. The verifier is not the bottleneck and is not changed in what it accepts.
