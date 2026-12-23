# ADR 0009: Graph-enhanced lexical retrieval, with dense retrieval evaluated but not served

- Status: Accepted
- Recorded: 2026-12-23, Mission 05.
- Builds on: ADR 0008 (section retrieval, deterministic routing). ADR 0007
  (claim verification) is unchanged.

## Context

Mission 05A added a BM25 section index behind the `search_knowledge` tool.
Mission 05 asked whether ontology-derived signals improve retrieval over
lexical, dense and hybrid baselines, without assuming they do. The full
comparison is in
[docs/evaluation/retrieval/REPORT.md](../evaluation/retrieval/REPORT.md).
Measured on the 150-question dev population (runtime protocol, no
annotations at query time):

- BM25 MRR 0.746, dense 0.818, hybrid (RRF) 0.793.
- Graph mechanisms raise every base: final BM25 0.956, final dense 0.970,
  final hybrid 0.960. Final dense against final BM25: +0.014 MRR, 95%
  interval [-0.009, 0.038].
- The largest effect is a version policy read from the question's wording.
  Document lineage and document-class preference were designed after dev
  failures, so their gains are not established beyond dev.

## Decision

1. **One retriever contract** (`medgraph.retrieval.contracts`). Each
   retriever takes a query (text plus the parsed QuestionSpec) and a scope.
   It returns ranked section results, each with a provenance list, plus the
   documents it excluded and why. Lexical, dense, fused and graph retrievers
   all implement it, so they can be compared and swapped.
2. **Served configuration**: BM25 wrapped by `GraphRetriever` with
   `entity_promote`, `lineage` and `doc_class` (`DEFAULT_TOOL_MECHANISMS`).
   In the tool, superseded documents are excluded by the explicit
   `include_superseded` argument (default false). The router's version route
   sets it to true when a question asks whether an older instruction still
   holds, and the model sets it in its own calls. The wording-based `version`
   mechanism is the experiment's stand-in for that argument. Each result
   carries its graph reasons and path. The tool response names the method
   and links the evaluation.
3. **Graph signals rank and do not assert.** A graph mechanism may exclude a
   superseded document, move a document up, or add a document reached
   through `supersedes`, `documents` or `appliesTo`. It never creates a
   claim, never changes asserted or inferred facts, and its output is not
   evidence. Claims still need ledger evidence and pass the unchanged
   verifier.
4. **Bounds.** Base depth 200 sections; lineage follows `supersedes` only
   from documents the question names by ID; expansion (off) is one hop over
   outgoing `dependsOn` from a single named part, at most 3 documents.
5. **Dense retrieval** (`nomic-embed-text:v1.5` through local Ollama, exact
   cosine over a cached JSON index) is kept for evaluation and future use,
   but it is not served by the API. The index is bound to the dataset,
   passages, model and digest, and refuses a mismatch. The embedder refuses
   non-loopback hosts and untagged models. Offline tests use a fake embedder,
   and the static snapshot needs no Ollama.
6. **Off by default**: entity association and dependency expansion. They did
   not improve any metric.
7. **No score thresholds** for knowledge gaps. Gap statements come from the
   graph and the completeness check.

## Consequences

- Retrieval needs no model, and the hosted static snapshot is unaffected.
- The served ranking was chosen on dev, and two of its mechanisms were
  designed there. A held-out evaluation is needed before claiming the gain
  in general.
- On the model-assisted path the model writes the search query and often
  drops the words the class and lineage mechanisms read. That path benefits
  less than the evaluation suggests.
- Section-level ranking within a document stays weak (best section hit@1
  0.181). Evidence selection still depends on the returned section text.
- Adding dense retrieval later means a running Ollama with the exact digest
  on the serving host. The readiness check would need to cover it.
