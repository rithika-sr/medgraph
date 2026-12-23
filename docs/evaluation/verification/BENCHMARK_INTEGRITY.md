# Benchmark integrity in Mission 04

The Mission 03 corpus has dev, held-out and challenge partitions. Mission 04
tuned the verifier and the agent prompt on dev only. This records what keeps
held-out and challenge data out of that loop, and what does not.

## What was used

| Data | Used for |
|---|---|
| Dev questions and annotations (506) | eligibility, deterministic dev evaluation, live run selection, prompt changes |
| Held-out (152) and challenge (55) | nothing; not opened, not scored |
| Review packet, protected rows (22) | nothing; the review tool can export them only on request, outside the repository |
| Benchmark fingerprint | unchanged: `medgraph.corpus check` passes |

The dev set was used for tuning (two verifier fixes and two prompt changes
followed dev results), so dev results are not an unbiased estimate. See
[`VERIFICATION_REPORT.md`](VERIFICATION_REPORT.md).

## Safeguards in code

Tested in `backend/tests/test_benchmark_integrity.py`:

- Runtime code (API, agent, verification, snapshot) never names the question
  data, the corpus or evaluation packages, annotation files, reference answers
  or split files.
- Importing the API and agent loads no corpus or evaluation module (checked in
  a subprocess).
- The agent's tools are the fixed five and read no files.
- The dev loader selects rows by question ID before parsing, so a held-out or
  challenge line is never parsed (tested with a deliberately broken
  non-dev line).
- Evaluation outputs are written only under `docs/evaluation/verification/`.

## Limits

These are procedural, not cryptographic. Held-out and challenge answers are
in the same repository and readable by anyone working on it, including the
person tuning the agent. Recommended before a held-out run is used as a
result:

- Move held-out and challenge references to storage the implementer cannot
  read, keyed by question ID, with a published hash.
- Score held-out once per frozen agent version, and record the version and
  fingerprint with the score.
- Add held-out false-premise questions (none exist on the test side today).
