# Retrieval evaluation (Mission 05)

Question: does ontology-enhanced retrieval measurably improve on lexical,
dense and conventional hybrid retrieval in MedGraph? The answer below comes
from measured runs on the 150-question dev retrieval population only. It is
not a blind benchmark: the dev split was used both to find failures and to
measure them, and two of the graph mechanisms were added after the first run
showed dev failures (see "Tuning on dev" below). Held-out and challenge
annotations were not opened.

All numbers come from
[runs/20261223T205758Z-8ac39d9](runs/20261223T205758Z-8ac39d9/) (results,
per-question ranks, configuration written before the run, and
`analysis.json`). The first run,
[runs/20261223T205542Z-df82fb7](runs/20261223T205542Z-df82fb7/), is kept
as recorded. It has the same ranking results, but its `dense_document`
latency includes uncached embedding calls.

Reproduce (offline data, local Ollama on 127.0.0.1 with
`nomic-embed-text:v1.5`):

```bash
cd backend
MEDGRAPH_SOURCE=offline uv run --offline python -m medgraph.retrieval.dense check
MEDGRAPH_SOURCE=offline uv run --offline python -m medgraph.evaluation.retrieval_experiment
MEDGRAPH_SOURCE=offline uv run --offline python -m medgraph.evaluation.retrieval_experiment --analyze <run folder>
```

Each run writes a new folder `<UTC time>-<commit>` and refuses to reuse one.
`--no-dense` runs the lexical and graph methods without Ollama.

## 1. Baseline reproduced

Before any change, the Mission 05A numbers were reproduced exactly from the
committed artifacts:

- retrieval hit@1, hit@3 and hit@5: 112, 133 and 134 of 150; MRR 0.815;
- entity resolution: 8 of 396 questions with a wrong entity; component
  recall 249 of 412;
- routed dev evaluation: 228 routed, 226 behave as expected;
- benchmark fingerprint `58d30afa…d2eeb`, still current.

The Mission 05A retrieval protocol has two problems this mission found and
kept visible:

- **Annotation leak.** It excluded superseded documents using the
  *annotated* intent (INT-06 or INT-08). A system at run time does not know
  the annotation.
- **Misnamed metric.** Its "recall@k" is hit@k: at least one relevant
  document in the top k.

Both protocols are reported. `m05a` reproduces the old numbers exactly. The
primary `runtime` protocol uses no annotation at query time: the version
policy reads the question's own wording.

## 2. BM25 audit

| Item | Value |
| --- | --- |
| Unit | one section of an article or procedure, plus its document's title terms (165 passages from 37 documents) |
| Fields | section text and document title; IDs and labels are not indexed |
| Tokens | lowercase `[a-z0-9]+`, 80 stopwords removed, light suffix stripping ("imaging" and "images" both become "imag") |
| Formula | Okapi BM25, idf `ln(1 + (N - n + 0.5) / (n + 0.5))`, k1 1.2, b 0.75 |
| Filters | entity scope, document types, include superseded (tool arguments) |
| Ties | score, then document ID, then section order |
| Provenance | matched terms and score per section; index version `bm25-sections/1`; passages fingerprint bound to the dataset fingerprint |
| Build | 0.47 ms, 1,975 postings, in memory from verified rows |

Failure categories found on dev (BM25, runtime protocol):

- an older revision above the current one: 27 of 150 questions;
- a hard negative above the first relevant document: 30;
- graph-traversal questions, whose wording names a part or record but not
  the words of the document: MRR 0.368 over 28;
- version questions (INT-06): MRR 0.626 over 58;
- an article and a procedure about the same part competing for rank 1.

## 3. Methods compared

All methods implement one contract (`medgraph.retrieval.contracts`): a query
and scope in; ranked section results out, each with a provenance list (the
lexical or dense score, fusion, or the graph path that moved it). Exclusions
are listed, not silently dropped.

- **bm25**: the existing index.
- **dense**: `nomic-embed-text:v1.5` (Ollama digest `0a109f42…5e59f`, 768
  dimensions, L2-normalised by MedGraph, `search_document:` and
  `search_query:` prefixes). Exact cosine search over a cached JSON index in
  `data/indexes/dense/`, no vector database. The index checks its own
  fingerprint, the dataset fingerprint, passages, dimensions, model and digest
  before use, and refuses a mismatch. Rebuilding gives a byte-identical file.
- **dense_document**: the same model, one vector per whole document.
- **hybrid**: reciprocal rank fusion of bm25 and dense, k 60, depth 20.
- **Graph mechanisms**, added one at a time on each base:
  - `version`: when the question does not ask about revisions, drop
    superseded documents (decided from the wording, not the annotation);
  - `entity_filter` or `entity_promote`: keep, or move up, documents about
    the resolved part (or the parts of a resolved system);
  - `associate`: add documents about the resolved entity that matched no
    words;
  - `lineage`: for a document the question names by ID, add its supersession
    chain, newest first;
  - `doc_class`: when the question asks for an article or a procedure, move
    that class up;
  - `expand`: add documents about parts the named part depends on, one hop,
    at most 3.

Graph mechanisms only reorder, add or exclude documents. They create no
facts: retrieval output is never a claim, and the verifier still checks
every claim against the ledger and the dataset.

## 4. Results (runtime protocol, 150 dev questions)

Definitions:

- hit@k: share of questions with a relevant document (grade 2 or more) in
  the top k.
- recall@5: relevant documents found in the top 5 over all relevant
  documents (206).
- complete@5: every required-evidence set has a member in the top 5.
- section hit@1: the annotated section is ranked first (94 questions carry
  section references).
- The last two columns count questions where a hard negative, or an older
  revision of a relevant document, ranks above the first relevant document.

| Method | hit@1 | hit@3 | hit@5 | recall@5 | MRR | nDCG@5 | complete@5 | section hit@1 | hard neg. above | older rev. above |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bm25 | 0.627 | 0.867 | 0.880 | 0.835 | 0.746 | 0.759 | 0.860 | 0.074 | 30 | 27 |
| bm25+version | 0.747 | 0.887 | 0.893 | 0.854 | 0.814 | 0.812 | 0.873 | 0.117 | 7 | 5 |
| bm25+version+entity_promote | 0.773 | 0.893 | 0.893 | 0.854 | 0.830 | 0.825 | 0.873 | 0.138 | 7 | 5 |
| bm25+version+entity_promote+lineage+doc_class | 0.920 | 0.993 | 1.000 | 0.990 | 0.956 | 0.954 | 0.987 | 0.160 | 7 | 5 |
| dense | 0.727 | 0.887 | 0.933 | 0.898 | 0.818 | 0.831 | 0.927 | 0.149 | 16 | 16 |
| dense+version | 0.807 | 0.927 | 0.933 | 0.893 | 0.868 | 0.867 | 0.927 | 0.170 | 2 | 2 |
| dense+version+entity_promote | 0.813 | 0.927 | 0.927 | 0.888 | 0.869 | 0.868 | 0.920 | 0.181 | 2 | 2 |
| dense+version+entity_promote+lineage+doc_class | 0.940 | 1.000 | 1.000 | 0.995 | 0.970 | 0.972 | 0.993 | 0.181 | 2 | 2 |
| dense_document | 0.747 | 0.853 | 0.893 | 0.859 | 0.816 | 0.815 | 0.893 | n/a | 9 | 8 |
| hybrid | 0.680 | 0.893 | 0.907 | 0.874 | 0.793 | 0.803 | 0.893 | 0.106 | 26 | 23 |
| hybrid+version | 0.793 | 0.920 | 0.920 | 0.879 | 0.856 | 0.849 | 0.907 | 0.149 | 6 | 4 |
| hybrid+version+entity_promote+lineage+doc_class | 0.927 | 1.000 | 1.000 | 0.990 | 0.960 | 0.958 | 0.987 | 0.160 | 6 | 4 |

Every other ablation row (entity_filter, associate, expand, the ladders
without entity_promote) is in `results.json`.

## 5. Paired comparisons

Paired over the same 150 questions. The sign test counts hit@1 wins and
losses. The MRR difference has a 95% bootstrap interval (2,000 resamples,
seed 7). These are dev-set comparisons with many methods tried, so p-values
are descriptive, not a significance claim.

| Comparison | hit@1 wins / losses | sign test p | MRR difference [95% CI] |
| --- | --- | --- | --- |
| bm25+version vs bm25 | 18 / 0 | 7.6e-06 | +0.068 [0.042, 0.097] |
| bm25+version+entity_promote vs bm25 | 23 / 1 | 3.0e-06 | +0.084 [0.051, 0.116] |
| dense vs bm25 | 20 / 5 | 0.0041 | +0.071 [0.035, 0.108] |
| dense_document vs bm25 | 26 / 8 | 0.0029 | +0.070 [0.021, 0.122] |
| hybrid vs bm25 | 10 / 2 | 0.039 | +0.047 [0.021, 0.073] |
| dense+version+entity_promote vs bm25+version+entity_promote | 13 / 7 | 0.26 | +0.039 [0.005, 0.078] |
| lineage added to bm25+version+entity_promote | 16 / 0 | 3.1e-05 | +0.104 [0.060, 0.158] |
| doc_class added after lineage (bm25) | 6 / 0 | 0.031 | +0.022 [0.007, 0.041] |
| final dense vs final bm25 | 7 / 4 | 0.55 | +0.014 [-0.009, 0.038] |
| final hybrid vs final bm25 | 2 / 1 | 1.0 | +0.004 [-0.007, 0.017] |
| final dense vs final bm25, 90 untouched questions | 4 / 4 | 1.0 | +0.004 [-0.026, 0.033] |

Read from the main table: adding `entity_promote` after the version policy
changes MRR by +0.016 (bm25), +0.001 (dense) and -0.001 (hybrid), and one
vector per document (`dense_document`) is no better than one per section
(0.816 against 0.818).

## 6. What the graph adds, and how much of it is tuning

- **Version policy** is the largest single effect on every base. It removes
  older revisions from the top ranks (27 to 5 for BM25) and is decided from
  the question's wording.
- **Entity promotion** adds little once the version policy is on (+0.016,
  +0.001 and -0.001 MRR).
- **Association and one-hop expansion** do not help: association is slightly
  worse, and expansion leaves every metric unchanged (12 questions had an
  expanded document in the top 5 without changing which relevant document
  came first). Both stay off.
- **Tuning on dev.** `lineage` and `doc_class` were added after run 1 showed
  dev failures, and their gains are on the subsets they were built for. On
  the 24 questions that name a document, lineage reaches MRR 1.0 for every
  base. Those questions are a templated family, so this is effectively a
  graph lookup. `doc_class` applies to the 45 questions that ask for an
  article or a procedure.
- **The 90 questions neither mechanism touches** are the fairest view:

| Base | MRR alone | MRR with version + entity_promote |
| --- | --- | --- |
| bm25 | 0.818 | 0.957 |
| dense | 0.870 | 0.961 |
| hybrid | 0.852 | 0.957 |

On those 90 questions the final methods equal `+version+entity_promote`,
because lineage and doc_class do not apply. Final dense against final BM25
differs by +0.004 MRR there (4 wins, 4 losses). On the 24 questions that name
a document, BM25 with version and entity promotion reaches only MRR 0.347;
lineage takes every base to 1.0.

Answer to the research question: on this dev set, graph-derived ranking
signals (mainly the version policy, then document lineage and class)
improve every base retriever by a wide margin, and once they are applied the
base retriever matters little. Dense retrieval alone beats BM25 alone, but
not after the graph signals. Hybrid fusion did not beat dense. Because two
mechanisms were designed on dev, the size of their gains on unseen
questions is not established.

## 7. By category (MRR)

| Category (n) | bm25 | bm25 final | dense | dense final | hybrid | hybrid final |
| --- | --- | --- | --- | --- | --- | --- |
| INT-01 fix or repair (36) | 0.845 | 0.986 | 0.892 | 0.986 | 0.870 | 0.986 |
| INT-02 cause (24) | 0.799 | 0.924 | 0.800 | 0.938 | 0.847 | 0.944 |
| INT-03 checks (30) | 0.801 | 0.950 | 0.917 | 0.967 | 0.833 | 0.933 |
| INT-06 current version (58) | 0.626 | 0.953 | 0.729 | 0.983 | 0.694 | 0.963 |
| INT-08 superseded only (2) | 1.000 | 1.000 | 0.750 | 0.750 | 1.000 | 1.000 |
| document reading (88) | 0.814 | 0.956 | 0.873 | 0.966 | 0.848 | 0.956 |
| graph traversal (28) | 0.368 | 0.902 | 0.511 | 0.964 | 0.456 | 0.923 |
| multi-document (14) | 0.917 | 1.000 | 0.964 | 0.964 | 0.964 | 1.000 |
| record lookup (20) | 0.858 | 1.000 | 0.900 | 1.000 | 0.900 | 1.000 |

"final" is `+version+entity_promote+lineage+doc_class`.

Remaining top-1 failures for the best method (9, all at rank 2):

- an article and a procedure about the same part (6: QC-00017, QC-00018,
  QC-00023, QC-00045, QC-00046, QC-00197);
- "newest knowledge article" questions where the superseded article still
  ranks first (QC-00086, QC-00092);
- QC-00440.

Section-level ranking stays weak for every method (best 0.181 hit@1). The
right document usually comes first, but the annotated section within it
often does not.

## 8. Knowledge gaps

On the 92 dev questions labelled as knowledge gaps:

| Method | gap questions with results | AUROC of top score, answerable vs gap |
| --- | --- | --- |
| bm25 | 68 of 92 | 0.827 |
| dense | 92 of 92 | 0.777 |
| hybrid | 92 of 92 | 0.756 |

Dense and hybrid always return something, so an empty result never signals
a gap for them. No score threshold was adopted: none is calibrated, and gap
statements still come from the graph (no `documents` edge) and from the
completeness check, not from a retrieval score.

## 9. Costs

| Item | Value |
| --- | --- |
| BM25 build | 0.47 ms, in memory |
| Dense section index build | 1.45 s (165 embedding calls in batches of 32); file 1.34 MB; 8.5 MB in memory |
| Dense document index | 0.30 MB |
| Query embedding | median 9.4 ms, p95 10.5 ms (local Ollama) |
| Rank latency, median | bm25 about 0.2 to 0.3 ms; dense about 2.3 to 2.7 ms after the embedding; hybrid about 2.5 to 3 ms |
| Runtime dependency | dense and hybrid need a running Ollama with the exact model digest; BM25 and the graph need nothing |

## 10. Decision

- The `search_knowledge` tool ranks with **BM25 plus the graph mechanisms**
  `entity_promote`, `lineage` and `doc_class` (`DEFAULT_TOOL_MECHANISMS`).
  It excludes superseded documents through its explicit `include_superseded`
  argument (default false) rather than the wording-based `version`
  mechanism, which is the experiment's stand-in for that argument. It needs no model, it is the smallest
  configuration within the confidence interval of the best method, and it
  keeps static hosting and offline tests free of Ollama.
- Dense retrieval stays implemented and evaluated, but is not wired into the
  API. Its gain over BM25 disappears once the graph signals are applied
  (+0.014 MRR, interval [-0.009, 0.038]), and it would add a model dependency
  to every search.
- `associate` and `expand` are off.
- The result is recorded either way. If a future held-out evaluation
  disagrees, the methods and indexes are here to re-run.

See [ADR 0009](../../adr/0009-graph-enhanced-lexical-retrieval.md).

## 11. In the live agent

The tool applies the mechanisms to the query it receives. On the
model-assisted path the model writes that query and usually shortens it
("image ghosting" for "Is there an article about image ghosting on the
MR-15?"), so words like "article" or a document ID that `doc_class` and
`lineage` read are often gone. The evaluation above uses the full question.
How much of the gain survives the model's rewriting was not measured.
