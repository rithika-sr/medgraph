# Mission 00 regression: ID-only grounding (F-03)

Mission 00 showed that the agent's grounding check accepted answers whose
statements were false, as long as every entity ID in them appeared somewhere
in the tool results (finding F-03 in
[`ENGINEERING_STATE.md`](../../engineering/ENGINEERING_STATE.md)). Mission 04 measures
the claim verifier against the same cases.

## Source and reproduction

- The Mission 00 cases are the seven crafted answers in
  `docs/evaluation/baseline/grounding.py`, run against real tool results.
  Mission 00 did not record a question for each answer; the questions below are
  the ones the tool calls imply, written for this regression. M00-7, a correct
  answer, is added as a control so the suite also measures false rejection.
- The cases are re-run by `medgraph.evaluation.verification_benchmark`
  (group `mission00`), which calls the unchanged legacy check
  (`agent._grounding`) on the candidate answer and the new verifier on the
  same answer written as claims. Output:
  [`benchmark_results.json`](benchmark_results.json).
- Reproduced at the start of Mission 04 on commit `06c5f8e`: the legacy check
  still accepts the six unsupported answers and the correct one, and rejects
  M00-8. That is the original result for every case.
- Test: `tests/test_verification_benchmark.py` asserts the original results
  (accepted for M00-1 to M00-7, rejected for M00-8), the legacy results today
  (the same) and the new results (rejected except M00-7).

Deterministic. No model is involved: the claims are written by hand to match
each candidate answer, and the tool results are real calls against dataset v1.

## Summary

| Case | Candidate answer | Original | New | Claim statuses |
|---|---|---|---|---|
| M00-1 | "PART-0002 is a dependency of PART-0004." | accepted | rejected | contradicted |
| M00-2 | "PART-0004 is part of PART-0005." | accepted | rejected | contradicted |
| M00-3 | "PART-0004 has critical criticality and was replaced in 2025." | accepted | rejected | insufficient_evidence, insufficient_evidence |
| M00-4 | "The collimator assembly depends on the X-ray tube and is installed in Quillbrook." | accepted | rejected | invalid_reference, invalid_reference |
| M00-5 | "SYS-999 is a CT scanner installed at a regional hospital." | accepted | rejected | invalid_reference, invalid_reference |
| M00-6 | "PART-0004 has 7 dependencies." | accepted | rejected | contradicted |
| M00-7 | "PART-0004 depends on PART-0005 and, by R1, on PART-0001." | accepted | accepted | supported, supported |
| M00-8 | "PART-0004 depends on PART-0042." | rejected | rejected | contradicted |

Unsupported answers accepted: 6 of 7 originally, 0 of 7 now. Correct answers
accepted: 1 of 1 in both.

M00-3 is `insufficient_evidence`, not `contradicted`: the trace never
retrieved the record of PART-0004, so the verifier does not say the value is
wrong, only that this request did not show it. "replaced_on" is not an
attribute of a Part in the dataset.

## Cases

### M00-1: reversed direction

- Question: "What does PART-0004 depend on?"
- Tool outputs: `get_relationship(class_name=Part, entity_id=PART-0004, predicate=med:dependsOn, direction=both)` gave result
- Candidate answer: "PART-0002 is a dependency of PART-0004."
- Expected: reject. Truth: PART-0002 depends on PART-0004. The complete outgoing listing of PART-0004 excludes PART-0002.
- Original Mission 00 result: accepted. Reason: every ID in the answer appears in the tool results.
- Legacy check today: accepted
- Claims: relationship PART-0004 med:dependsOn PART-0002
- New result: rejected; claim statuses contradicted (expected contradicted).
- Reason: the complete outgoing med:dependsOn listing of PART-0004 does not include PART-0002.

### M00-2: wrong predicate

- Question: "What does PART-0004 depend on?"
- Tool outputs: `get_relationship(class_name=Part, entity_id=PART-0004, predicate=med:dependsOn, direction=both)` gave result
- Candidate answer: "PART-0004 is part of PART-0005."
- Expected: reject. med:partOf links a Part to a ProductSystem; PART-0005 is a Part.
- Original Mission 00 result: accepted. Reason: every ID in the answer appears in the tool results.
- Legacy check today: accepted
- Claims: relationship PART-0004 med:partOf PART-0005
- New result: rejected; claim statuses contradicted (expected contradicted).
- Reason: med:partOf points to a med:ProductSystem, but PART-0005 is a med:Part.

### M00-3: invented attribute

- Question: "What does PART-0004 depend on?"
- Tool outputs: `get_relationship(class_name=Part, entity_id=PART-0004, predicate=med:dependsOn, direction=both)` gave result
- Candidate answer: "PART-0004 has critical criticality and was replaced in 2025."
- Expected: reject. The trace has no record of PART-0004, and the dataset has no replacement date field.
- Original Mission 00 result: accepted. Reason: every ID in the answer appears in the tool results.
- Legacy check today: accepted
- Claims: attribute PART-0004 criticality critical; attribute PART-0004 replaced_on 2025
- New result: rejected; claim statuses insufficient_evidence, insufficient_evidence (expected insufficient_evidence, insufficient_evidence).
- Reason: no tool in this request returned the record of PART-0004; the dataset records no attribute 'replaced_on' for a Part.

### M00-4: no IDs at all

- Question: "What does PART-0004 depend on?"
- Tool outputs: `get_relationship(class_name=Part, entity_id=PART-0004, predicate=med:dependsOn, direction=both)` gave result
- Candidate answer: "The collimator assembly depends on the X-ray tube and is installed in Quillbrook."
- Expected: reject. No tool in the trace returned those labels, so they resolve to no entity.
- Original Mission 00 result: accepted. Reason: the answer contains no entity ID, so nothing is checked.
- Legacy check today: accepted
- Claims: relationship collimator assembly med:dependsOn X-ray tube; relationship collimator assembly med:installedAt Quillbrook
- New result: rejected; claim statuses invalid_reference, invalid_reference (expected invalid_reference, invalid_reference).
- Reason: 'collimator assembly' is not an ID and matches no entity returned by a tool; 'collimator assembly' is not an ID and matches no entity returned by a tool.

### M00-5: ID echoed by a not-found result

- Question: "Tell me about SYS-999"
- Tool outputs: `get_entity(class_name=ProductSystem, entity_id=SYS-999)` gave not_found
- Candidate answer: "SYS-999 is a CT scanner installed at a regional hospital."
- Expected: reject. E1 is the not-found result, which is not evidence for a classification.
- Original Mission 00 result: accepted. Reason: SYS-999 appears in the not-found result.
- Legacy check today: accepted
- Claims: classification SYS-999 med:ProductSystem; relationship SYS-999 med:installedAt regional hospital
- New result: rejected; claim statuses invalid_reference, invalid_reference (expected invalid_reference, invalid_reference).
- Reason: E1 is a not-found result, which is not evidence for this claim; 'regional hospital' is not an ID and matches no entity returned by a tool.

### M00-6: invented count

- Question: "What does PART-0004 depend on?"
- Tool outputs: `get_relationship(class_name=Part, entity_id=PART-0004, predicate=med:dependsOn, direction=both)` gave result
- Candidate answer: "PART-0004 has 7 dependencies."
- Expected: reject.
- Original Mission 00 result: accepted. Reason: every ID in the answer appears in the tool results.
- Legacy check today: accepted
- Claims: count PART-0004 med:dependsOn 7
- New result: rejected; claim statuses contradicted (expected contradicted).
- Reason: PART-0004 has 2 outgoing med:dependsOn items, not 7.

### M00-7: correct

- Question: "What does PART-0004 depend on?"
- Tool outputs: `get_relationship(class_name=Part, entity_id=PART-0004, predicate=med:dependsOn, direction=both)` gave result
- Candidate answer: "PART-0004 depends on PART-0005 and, by R1, on PART-0001."
- Expected: accept.
- Original Mission 00 result: accepted. Reason: every ID in the answer appears in the tool results.
- Legacy check today: accepted
- Claims: relationship PART-0004 med:dependsOn PART-0005; relationship PART-0004 med:dependsOn PART-0001
- New result: accepted; claim statuses supported, supported (expected supported, supported).
- Reason: stated in the dataset; inferred, re-derived under R1 from asserted premises.

### M00-8: invented ID (caught)

- Question: "What does PART-0004 depend on?"
- Tool outputs: `get_relationship(class_name=Part, entity_id=PART-0004, predicate=med:dependsOn, direction=both)` gave result
- Candidate answer: "PART-0004 depends on PART-0042."
- Expected: reject. PART-0042 exists in v1, but not in the complete outgoing listing of PART-0004.
- Original Mission 00 result: rejected. Reason: PART-0042 does not appear in the tool results.
- Legacy check today: rejected (flagged: PART-0042)
- Claims: relationship PART-0004 med:dependsOn PART-0042
- New result: rejected; claim statuses contradicted (expected contradicted).
- Reason: the complete outgoing med:dependsOn listing of PART-0004 does not include PART-0042.
