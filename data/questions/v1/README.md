# Question corpus qc-v1 / benchmark bench-v1

Synthetic questions about dataset v1 (seed 42), with answer keys and frozen
evaluation partitions. Everything is invented; see
[docs/evaluation/QUESTION_CORPUS.md](../../../docs/evaluation/QUESTION_CORPUS.md).

| File | Contents |
| --- | --- |
| `questions.jsonl` | what was asked (the only file a system under test may read) |
| `annotations.jsonl` | answer keys: intent, answerability, evidence, hard negatives, claims |
| `splits.jsonl` | partition and leakage group per question |
| `corpus_manifest.json` | counts, dataset binding, fingerprints |
| `seed_audit.json` | where each Mission 01 question landed |
| `taxonomy.json`, `config.json` | hand-written inputs |
| `review/` | human-review packet (no review done yet) |

Generated files are written by `uv run python -m medgraph.corpus build`
(from `backend/`). Do not edit them by hand: QC-19 and the reproduction
check will fail. Do not edit v1 after a result on it has been reported;
follow docs/evaluation/EVALUATION_PROTOCOL.md section 5.

Do not tune anything on `heldout` or `challenge`.
