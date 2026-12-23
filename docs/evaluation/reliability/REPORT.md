# Mission 05A reliability report

Dev partition only. Labels are rule-derived and not human-reviewed (F-16);
every score below is "against rule-derived keys, not human-reviewed". Model:
qwen2.5:7b on local Ollama, temperature 0, 6-step limit, 55 s request
deadline, strict citations. Recorded 2026-12-23.

Files in this folder:

| File | What it holds |
|---|---|
| `ROOT_CAUSES.md` | Earliest failing stage per Mission 04 failure, written before any change |
| `component_results.json` | Entity resolution, understanding, retrieval and routed metrics on all 506 dev questions (no model) |
| `component_results_first_pass.json` | The same before the rules tuned on dev failures |
| `live_dev_run_{offline,snowflake}_run{1,2}.json` | The 26 Mission 04 live dev questions, live model, routing on |
| `live_dev_run_offline_model_only_run{1,2}.json` | The same 26 with routing off: the model-assisted path alone |
| `live_regression_run_{offline,snowflake}_run{1,2}.json` | The 20-question Mission 05A regression suite |
| `live_run_log.txt` | Printed output of the clean live pass |
| `first_live_pass/` | An earlier pass kept as evidence, not as a result (see its README) |
| `before_after.json` | Mission 04 against Mission 05A, built from the saved runs |
| `citation_policies.json` | Strict against repair on the recorded model-path claims |

The clean live pass ran at commits `f5027c0` and `89d7c2e`, which have
identical `backend/` and `data/` trees (only docs and web differ); every
report records `uncommitted_source_changes: false`.

## 1. Before and after (26 live dev questions)

Mission 04 values are from its saved offline run; its Snowflake run is the
same except where noted.

| Metric | Mission 04 | Mission 05A, routing on (4 runs) | Mission 05A, routing off (2 runs) |
|---|---|---|---|
| Live LLM tests (8, unchanged) | 5/8 | 8/8 in 4 of 4 runs, offline and Snowflake | not run |
| Expected behaviour | 9/26 (a second run: 7/26) | 26/26 every run | 14/26 both runs |
| Answer-key claims delivered | 2/16 | 8/16 | 3/16 |
| Unsupported claims in final answers | 0 | 0 | 0 |
| Relevant answers (answer-level rubric) | 6/26 | 20/26 | 9/26 |
| Answers naming an ID that is not the question's own | 5 | 6 (see below) | 3 |
| Incorrect abstentions (answerable, but abstained) | 4 | 0 | 1 |
| Errors or timeouts | 0 (second run: 2 errors) | 0 | 0 |
| Model calls | 88 model steps | 0 | 62 |
| Tool calls | 69 | 64 | 32 |
| Source queries | not measured | 58 | 15 |
| Median / max seconds, offline | 6.0 / 13.8 | 0.0 / 0.1 | 6.8 / 46.6 |
| Median / max seconds, Snowflake | 8.95 / 21.6 | 1.4 to 1.5 / 5.9 to 8.3 | not run |

Read with care:

- With routing on, all 26 questions are answered by deterministic routes
  and the model is never called. The 8 live LLM tests are also all routed
  now, so they no longer test the model. The improvement is the router's,
  not the model's.
- The model-assisted path alone also improved (14/26 against 9/26). The
  likely causes are `search_knowledge` and the resolved references passed to
  the model; this was not isolated. It still misses all 4 clarification
  questions, both unknown-name questions (CX-80) and both "still in place?"
  version questions.
- The 6 answers the rubric flags all name a document about the part asked
  about in a "checked:" list or as an older revision (KA-003, KA-011,
  PROC-009) that the annotations do not grade as relevant. Checked by hand,
  each is about the asked part. The rubric is ID-based and was not changed
  after seeing this.
- Some resolver rules and three synonyms were added after the first routed
  dev run (marked in `understanding/resolve.py` and ADR 0008), so the dev
  numbers overstate how this generalises. Held-out questions were not read.

## 2. Regression suite (20 questions, written for Mission 05A)

17/20 in all four runs (offline and Snowflake, two runs each). 17 routed,
all matched; 3 model-assisted, none matched:

| Question | Route | Result |
|---|---|---|
| RG-17 Compare the parts of SYS-001 and SYS-002 | model | `verification_failed`: the model answered in prose twice |
| RG-18 Which knowledge articles document parts of SYS-007? | model | `insufficient_evidence`: no verifiable claim (two-hop question, deliberately not routed) |
| RG-20 Is PART-0004 more critical than PART-0005? | model | `partially_answered`: both criticalities verified (medium), the comparison not stated; graded as a miss against `answer_with_citations` |

RG-10, RG-18 and RG-19 failed in the first live pass and led to fixes in
`468896c` (RG-18's fix is to stop answering it with a parts list). The suite
was therefore also used for tuning; it is a regression check, not an
independent test.

## 3. Components (506 dev questions, no model)

| Metric | First pass | Final |
|---|---|---|
| Component recall | 250/412 | 249/412 |
| Exact equipment set | 204/396 | 203/396 |
| Questions with a wrong resolved entity | 9/396 | 8/396 |
| Ambiguous questions with exact candidates | 8/10 | 8/10 |
| Missing-entity questions flagged | 16/44 | 34/44 |
| Missing-entity questions resolved to another part or record | 22/44 | 1/44 |
| Questions a route reads / agreement with the annotated intent | 245/506, 224/245 | 264/506, 250/264 |
| Questions routed / routed behaviour match | 208 / 189 | 228 / 226 |
| Routed answers with unsupported claims | 0 | 0 |
| Routed relevance (structural) | 198 relevant, 2 partial, 1 not relevant, 7 not checked | 222 relevant, 6 not checked |

Remaining routed mismatches: QC-00151 ("central station" reported as an
unknown name where the key expects "no documentation") and QC-00478 ("cooling
fan on our ultrasound cart" answered as the cart caster, which has no
documents, where the key expects "entity not found").

Retrieval, 150 eligible document questions, BM25 over sections:

| | recall@1 | recall@3 | recall@5 | MRR | hard negative above first relevant | older revision above first relevant |
|---|---|---|---|---|---|---|
| Unscoped | 0.747 | 0.887 | 0.893 | 0.815 | 9/150 | 7/150 |
| Scoped to the annotated system | 0.767 | 0.880 | 0.880 | 0.822 | 9/150 | 7/150 |

Note (Mission 05): this protocol dropped superseded documents using the
answer key. Without the annotation at query time, the same BM25 index scores
MRR 0.746 on these questions; that is the figure reported since. See
[retrieval REPORT.md](../retrieval/REPORT.md), section 1.

## 4. Citation policies

40 model-path requests from the saved runs (both model-only dev runs and the
four regression runs) were replayed: each request's tool calls were re-run
to rebuild its evidence ledger (every evidence ID matched the recording),
and the 136 recorded claims were verified under both policies. The strict
replay reproduced all 136 recorded statuses.

| Status | Strict | Repair |
|---|---|---|
| supported | 60 | 72 |
| contradicted | 38 | 38 |
| insufficient_evidence | 16 | 16 |
| invalid_reference | 22 | 10 |

Repair changed 12 claims (6 distinct, each seen in both runs) from
`invalid_reference` to `supported`. Judged by hand:

- QC-00002 (battery swap): KA-023 "Applies to battery pack on Patient
  Monitor Model PM-8." About the question's part, but it does not answer it.
- QC-00131 (CX-64 ring artifacts): PROC-004 Resolution, the collimator
  procedure. Not about the detector array the question concerns.
- QC-00134 (tube cooling pump repair): quotations from PROC-012 (x-ray
  tube), KA-013 (reagent pump), KA-010 (detector array) and PROC-004
  (collimator). None is about the tube cooling pump.

So 5 of the 6 rescued claims are off the question, and the sixth adds
nothing. Repair would raise "supported" without making answers better, and
it rewards a model that cites carelessly. Decision: **strict stays the
default; repair stays opt-in and off** (ADR 0008). Relevance would withhold
most of these, but the comparison shows repair buys nothing on these runs.

## 5. Offline and Snowflake

Same outcomes in every paired run (dev 26/26 and regression 17/20 on both).
The difference is time: a document question reads the record from Snowflake
(about 1.4 s median per question); relationship and classification routes
read the verified graph in memory and make no source query after the
readiness check. Verification no longer queries the source (it reads the
verified rows held in memory).

## 6. Not measured or not done

- Held-out and challenge partitions: not read.
- Human review: none recorded (0 of 58 dev, 0 of 22 protected rows).
- nDCG and bootstrap intervals.
- The worker thread is still not cancelled on an API timeout (F-08).
