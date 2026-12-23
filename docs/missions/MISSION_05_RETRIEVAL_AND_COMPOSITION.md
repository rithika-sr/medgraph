# Mission 05: Comparative retrieval, graph-enhanced knowledge discovery and compositional query execution

Record of what was built and verified.

- Retrieval results: [REPORT.md](../evaluation/retrieval/REPORT.md)
- End-to-end runs: [end_to_end/README.md](../evaluation/end_to_end/README.md)
- Decision: [ADR 0009](../adr/0009-graph-enhanced-lexical-retrieval.md)
- Review checkpoint: [batches/README.md](../../data/questions/v1/review/batches/README.md)

**Outcome: implemented and measured on dev.**

- On 150 dev questions, graph-derived ranking signals improve every base
  retriever. Once they are applied, BM25, dense and hybrid are within each
  other's confidence intervals, so the served ranking is graph-enhanced BM25
  and dense retrieval is not served.
- Two graph mechanisms were designed after dev failures, so the size of
  their gain beyond dev is not established.
- Comparison and two-hop questions are answered by typed, validated graph
  queries. The regression suite passes 25 of 25 without a model call.
- The model-assisted path alone improves from 14 to 17 of 26 and remains
  the weakest part.

## 1. Verified before-state (2026-12-23, commit `43274c9`)

- API on port 8000 was running pre-Mission-04 code. With the owner's
  authorization it was stopped and restarted from the current backend with
  the documented command:

  ```bash
  cd backend && uv run uvicorn medgraph.api.app:app --port 8000
  ```

  After the restart, `/health` was ok and `/ready` reported Snowflake, v1,
  with source and graph fingerprints equal to the dataset's. A direct query
  (parts of SYS-005) was answered by a route with 0 model calls. The web app
  on port 3000 accepted `agent-response/3`.
- The Ask page did not say whether model-assisted questions could run. Fixed
  in `39491da` (reads `/ready` `agent_runtime`).
- Mission 05A numbers reproduced exactly from committed artifacts:
  - retrieval: 112, 133 and 134 of 150 at 1, 3 and 5; MRR 0.815;
  - entity resolution: 8 of 396 wrong;
  - routed: 228 routed, 226 match.
  - The benchmark fingerprint `58d30afa…d2eeb` is current.
- Two problems found in the 05A retrieval protocol, reported, kept as the
  `m05a` protocol:
  - it read the annotated intent to exclude superseded documents;
  - its "recall@k" was hit@k.

## 2. What was built

| Part | Where |
| --- | --- |
| Common retriever contract with provenance and exclusions | `retrieval/contracts.py` |
| Lexical retriever over the 05A BM25 index | `retrieval/lexical.py` |
| Provider-independent embedder; Ollama embedder (loopback only, tagged model, digest recorded, task prefixes, L2 normalisation, explicit errors) | `retrieval/embeddings.py` |
| Dense index file bound to dataset, passages, model and digest; exact cosine; query cache; `build` and `check` CLI | `retrieval/dense.py`, `data/indexes/dense/` |
| Reciprocal rank fusion | `retrieval/fusion.py` |
| Graph retriever: version, entity filter or promotion, association, lineage, document class, one-hop expansion; bounded, with paths | `retrieval/graph.py` |
| Experiment: methods, ablation ladders, two protocols, metrics, categories, paired tests, gaps, costs; run folders never reused | `evaluation/retrieval_experiment.py` |
| `search_knowledge` ranks with graph-enhanced BM25 and reports graph reasons and the method | `agent/tools.py` |
| Typed composed graph queries (`graph-query/1`): traverse, compare_relations, compare_attribute | `understanding/compose.py`, `understanding/spec.py`, `agent/router.py`, `understanding/relevance.py` |
| Entity resolution: one reference with a span for each part written out in full | `understanding/resolve.py` |
| Live runs: output folder, never overwrite | `evaluation/live_run.py` |
| Review export of a chosen dev batch; 18-row batch | `evaluation/review.py`, `data/questions/v1/review/batches/` |
| Ask page: model availability; matched terms and graph reasons per searched document | `web/app/agent/` |

The only addition outside the repository is a local model:
`nomic-embed-text:v1.5` (Ollama digest `0a109f42…5e59f`), authorized by
the owner. There is no new Python or npm dependency. The dataset, ontology,
corpus, frozen benchmark, reasoner, verifier and Snowflake are unchanged.

## 3. Retrieval results (dev, runtime protocol)

| Method | hit@1 | hit@5 | MRR | nDCG@5 | older revision above |
| --- | --- | --- | --- | --- | --- |
| bm25 | 0.627 | 0.880 | 0.746 | 0.759 | 27 |
| dense | 0.727 | 0.933 | 0.818 | 0.831 | 16 |
| hybrid | 0.680 | 0.907 | 0.793 | 0.803 | 23 |
| bm25 + graph (served) | 0.920 | 1.000 | 0.956 | 0.954 | 5 |
| dense + graph | 0.940 | 1.000 | 0.970 | 0.972 | 2 |
| hybrid + graph | 0.927 | 1.000 | 0.960 | 0.958 | 4 |

- "+ graph" is `+version+entity_promote+lineage+doc_class`.
- Final dense vs final BM25: +0.014 MRR [-0.009, 0.038].
- On the 90 questions no dev-designed mechanism touches: +0.004.
- Ablations, categories, failures, gaps and costs are in the report.
- Association and expansion did not help and are off.

## 4. Compositional queries

The three regression questions the model path failed in Mission 05A now
route to typed plans:

- **RG-17**, compare the parts of two systems: `compare_relations`, both
  complete listings with counts.
- **RG-18**, articles about the parts of a system: `traverse`, two hops
  (`hasPart`, then incoming `documents`), bounded at 20 intermediate
  entities, otherwise falls back to the model path.
- **RG-20**, "is PART-0004 more critical than PART-0005": `compare_attribute`.
  It returns both values and states that the ontology types criticality as
  plain text, so no order is defined. The expected behaviour changed to
  `answer_partially_and_state_gap` (section 7).

No answer is hardcoded: each plan is read from the wording over resolved
entities and validated (classes, operation, attribute) before it runs.
Every result claim goes through the unchanged verifier. Five new regression
questions with different wording were added (RG-21 to RG-25). No dev
question uses these forms.

## 5. Entity resolution

The 8 dev questions counted as "wrong entity" in 05A were investigated:

| Questions | What happens | Classification |
| --- | --- | --- |
| QC-00201, 202, 205, 206, 207, 208 | The user names an entity under a false premise; the resolver resolves the entity the user named, the annotation lists the true referent | Scoring artifact: the resolver is right to keep the user's reference, and the router corrects the premise |
| QC-00200 | Two parts named in words; the resolver kept one; the annotation lists only one | Resolver limit (fixed) and incomplete annotation (still counted wrong) |
| QC-00176 | "ultrasound cart" read as the Cart caster part | Genuine error, not fixed |

- **Fix.** Several parts written out in full now each get a resolved
  reference with a span. Word-level matches stay a single best reading.
- **Before and after.** Component recall 249 to 250 of 412; exact component
  sets 203 of 396 (unchanged); wrong 8 of 396 (unchanged, for the reasons
  above); routed dev 228 and 226 (unchanged).
- **Considered and rejected.** Treating a part matched only through its
  modifier word as unresolved. On dev that rule would have removed 57
  matches, 51 of them correct ("gantry" for Gantry bearing), to fix about 6.
- QC-00176 stays a known error. It shares the structure of correct
  readings, and fixing it needs a phrase-level model of device names.
- Ambiguous cases are not counted as exact resolutions: the metric counts
  candidates separately (8 of 10 ambiguous questions have exactly the right
  candidates).

## 6. End-to-end

| Suite | Result | Model calls |
| --- | --- | --- |
| 26 dev, routing on, offline (2 runs) and Snowflake (1 run) | 26 of 26 each, identical answers | 0 |
| 25 regression, routing on, offline (2) and Snowflake (1) | 25 of 25 each, identical answers | 0 |
| 26 dev, routing off, offline (2 runs) | 17 and 17 of 26; 2 and 1 model timeouts | 53 and 56 |
| 8 live LLM tests, offline (`MEDGRAPH_LLM_IT=1`) | 8 passed (all routed) | 0 |

- Mission 05A: regression 17 of 20; routing off 14 of 26 with 62 model calls.
- Every routed answer comes from a deterministic route. No unsupported claim
  was shown in any run.
- The model path still answers ambiguous questions without asking.
- **Retrieval inside the agent.** The model rewrites the search query and
  usually drops the words the class and lineage mechanisms read. How much of
  the retrieval gain reaches the model path was not measured.

## 7. Changed test expectations

| Test or artifact | Change | Why |
| --- | --- | --- |
| RG-20 expected behaviour | `answer_with_citations` to `answer_partially_and_state_gap` | The dataset defines no order for criticality; the earlier expectation required an ordinal claim the data cannot support |
| `test_router.py` two-hop articles test | Expects the `compose` reading (traverse) instead of `open` | The question is now answered by a typed plan; the test keeps its guarantee that `hasPart` facts are not shown as the answer |
| `test_benchmark_integrity.py` | The runtime module list adds `retrieval` | New package; it must not import evaluation answers |
| `agent-examples.json` snapshot | Re-recorded offline | `search_knowledge` results gained `graph` and `ranking`; same 7 outcomes |

No test was deleted or weakened.

## 8. Verification (2026-12-23)

| Check | Result |
| --- | --- |
| `cd backend && uv run --offline pytest -q` | 583 passed, 23 skipped |
| `cd web && npm run lint && npm run build` | Pass |
| `uv run python -m medgraph.corpus check` | 0 violations; reproduction identical |
| `uv run python -m medgraph.validation --seed 42` | 0 violations |
| `uv run python -m medgraph.manifest --check` | up to date |
| `python -m medgraph.evaluation.verification_benchmark` | 61 of 61 claim statuses; answers 0 false accepts |
| `python -m medgraph.evaluation.dev_eval` | 502 items, 0 false accepts (as in Mission 05A) |
| `python -m medgraph.retrieval.dense check` | committed index matches dataset, passages, model and digest |
| Benchmark fingerprint | `58d30afa…d2eeb`, current; held-out and challenge annotations not opened |
| Snowflake | read only (readiness and one run per suite); not modified |

## 9. Human review checkpoint

Batch 1 is exported: 18 dev rows of the review packet, chosen to include
every answerability class and the hard cases above. Location, instructions
and the import and status commands are in the
[batch README](../../data/questions/v1/review/batches/README.md). Status: 0
of 58 dev rows and 0 of 22 protected rows reviewed. No judgment has been
recorded or assumed.

## 10. Limitations

- Every number is on dev. The dev set was used to find failures and to
  measure them, and `lineage` and `doc_class` were designed on it.
  Procedural separation (no held-out annotations opened, a fingerprinted
  benchmark) is not a blind benchmark.
- Labels and answer keys are rule-derived and not human-reviewed (F-16).
- Section-level ranking is weak for every method (best section hit@1
  0.181).
- No retrieval score threshold for gaps; dense and hybrid always return
  results.
- The routing diagram (`10-routing.svg`) does not show the composed routes.

## 11. Commits

`39491da`, `df82fb7`, `8ac39d9`, `a7c6ac2`, `ae76c25`, `64f9ed7`,
`8e57f0c`, `835e7c3`, `84ccc92`, `fc9d75d`, `3810fb1`, and the
documentation commit for this record. Nothing pushed or deployed.

## 12. Recommended next mission

Mission 06, question intelligence: embeddings of questions (the dense
infrastructure here can be reused with the `clustering:` prefix), intent
discovery, clustering, canonical questions, demand and coverage, and gaps.
Before reporting any result from it, the review batch should be done, so
that coverage is judged against reviewed labels.
