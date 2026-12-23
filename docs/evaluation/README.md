# Evaluation

How MedGraph's data, reasoning and agent are measured.

## Current contents

| Item | Purpose |
| --- | --- |
| [baseline/consistency.py](baseline/consistency.py) | Semantic consistency of generated relationships (F-01, F-02, F-04, F-05) |
| [baseline/reasoner_profile.py](baseline/reasoner_profile.py) | Rule shares, proof sizes, fixpoint check (F-12) |
| [baseline/grounding.py](baseline/grounding.py) | Answers the ID-only grounding check accepts (F-03); needs Snowflake |
| [baseline/drift.py](baseline/drift.py) | Snowflake contents versus the generator (F-07); needs Snowflake |
| [REASONER_PROFILE.md](REASONER_PROFILE.md) | What the reasoner computes and where it stops |
| [QUESTION_CORPUS.md](QUESTION_CORPUS.md) | The question corpus: contract, generation, demand log (Mission 03) |
| [ANNOTATION_GUIDELINES.md](ANNOTATION_GUIDELINES.md) | Intents, answerability, evidence, claims, provenance, review |
| [EVALUATION_PROTOCOL.md](EVALUATION_PROTOCOL.md) | Partitions, leakage, freeze, corrections, validation rules, future metrics |
| [CORPUS_QUALITY_REPORT.md](CORPUS_QUALITY_REPORT.md) | Measurements of qc-v1 |
| [verification/](verification/VERIFICATION_REPORT.md) | Mission 04: claim verifier benchmark, dev evaluation, live runs, Mission 00 regression, review workflow |

Run the scripts from `backend/`, for example:

```bash
uv run python ../docs/evaluation/baseline/consistency.py
```

The scripts are evidence for the Mission 00 findings. They are not part of the
test suite; once a finding is fixed, its check becomes a test.

## Planned

- Retrieval metrics (recall@k, MRR, nDCG) from Mission 05.
- Unsupported-claim and refusal rates for the agent from Mission 04.

Rules for every evaluation set: generated from ground truth, reviewed once,
then frozen; never edited in place; a new version for any change.
