# End-to-end answer runs (Mission 05)

Runs of the full agent (QuestionSpec, router or model loop, verifier,
relevance, completeness) against the local model `qwen2.5:7b` through Ollama
on 127.0.0.1. Dev questions only. Each run writes a new file and refuses to
replace one (`live_run --write --out`). Every run is kept here, including
runs with errors.

## Run folder 20261223T211127Z-8e57f0c

The runs started at commits `8e57f0c` and `fc9d75d`, as recorded in each
file's `config`. Between them only `evaluation/review.py` changed in
`backend/src`, and the agent code was the same. Dataset v1, fingerprint
`44b905ca…be5ff` in every run. `run_log.txt` is the console output.

Commands, from `backend/`:

```bash
MEDGRAPH_SOURCE=offline uv run --offline python -m medgraph.evaluation.live_run --write --out <folder> --tag run1
```

```bash
MEDGRAPH_SOURCE=offline uv run --offline python -m medgraph.evaluation.live_run --suite regression --write --out <folder> --tag run1
```

```bash
MEDGRAPH_SOURCE=offline uv run --offline python -m medgraph.evaluation.live_run --no-route --write --out <folder> --tag model_only_run1
```

```bash
uv run --offline python -m medgraph.evaluation.live_run --write --out <folder> --tag run1
```

The last command reads Snowflake through `backend/.env`, read-only. The
regression suite on Snowflake uses the same command with `--suite regression`.

| Run | Questions | Errors | Expected behaviour | Routed | Model calls | Claims proposed (supported) | Unsupported shown | Answer-key claims covered | Median ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dev, offline, run 1 | 26 | 0 | 26 | 26 | 0 | 47 (47) | 0 | 8 of 16 | 5.3 |
| dev, offline, run 2 | 26 | 0 | 26 | 26 | 0 | 47 (47) | 0 | 8 of 16 | 5.9 |
| dev, Snowflake, run 1 | 26 | 0 | 26 | 26 | 0 | 47 (47) | 0 | 8 of 16 | 1,580 |
| regression, offline, run 1 | 25 | 0 | 25 | 25 | 0 | 62 (62) | 0 | n/a | 4.9 |
| regression, offline, run 2 | 25 | 0 | 25 | 25 | 0 | 62 (62) | 0 | n/a | 5.1 |
| regression, Snowflake, run 1 | 25 | 0 | 25 | 25 | 0 | 62 (62) | 0 | n/a | 12.5 |
| dev, offline, routing off, run 1 | 26 | 2 | 17 | 0 | 53 | 41 (38) | 0 | 4 of 14 | 9,464 |
| dev, offline, routing off, run 2 | 26 | 1 | 17 | 0 | 56 | 50 (38) | 0 | 4 of 14 | 9,582 |

Repeatability:

- **Routed runs.** Identical between repeats and between the offline and
  Snowflake sources: same status and same answer text for every question.
- **Routing off.** The two runs agree on status for 25 of 26 questions.
  QC-00131 timed out in both runs (model request timeout). QC-00001 timed
  out only in run 1. During run 1, three questions were also sent to the
  model through the API for a frontend check, so Ollama was shared for part
  of that run.

With routing off, the model still answers the ambiguous questions QC-00002,
QC-00003 and QC-00004 instead of asking which device is meant. It also
fails QC-00012, QC-00021, QC-00030 and QC-00440.

Compared with Mission 05A (`docs/evaluation/reliability/`):

- regression suite: 25 of 25 (05A: 17 of 20; RG-17, RG-18 and RG-20 now
  route to composed graph queries; RG-21 to RG-25 are new);
- dev routed: unchanged (26 of 26);
- routing off: 17 of 26 in both runs (05A: 14 of 26), with 53 and 56 model
  calls (05A: 62).

These are 26 dev questions chosen by rule (up to the first four per answerability
class), scored against rule-derived keys that no human has reviewed.
