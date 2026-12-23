# ADR 0006: A rule-derived question corpus with separate answer keys and grouped, frozen splits

- Status: Accepted
- Recorded: 2026-12-23, Mission 03.

## Context

Missions 04 to 06 need questions with known answers: to verify claims, to
measure retrieval and to measure coverage. Mission 01 left 24 hand-written
questions. That is too few to measure anything, and they were written by
the author of the data they test.

The roadmap suggested templates plus paraphrases from the local model. The
Mission 03 brief asked for a corpus of about 1,000 questions that can be
reproduced without a model call, with ground truth never assigned by a
generating model.

## Options

| Option | Reproducible without a model | Label quality | Wording variety | Cost |
| --- | --- | --- | --- | --- |
| A. Hand-write every question and label | yes | high per item, slow; same author as the data | high | days of writing |
| B. Rules derive needs and answer keys from the records; hand-written frames and lexicon supply wording | yes, byte for byte | consistent with the records by construction; errors are systematic and visible | medium; template artifacts measurable | small |
| C. Rules for labels, local model (Ollama) for paraphrases, outputs frozen after review | only from the frozen files; regenerating needs the model and gives different text | labels as B; paraphrases need review | higher | model download, review time |
| D. A model writes questions and labels | no | labels unverifiable | high | not allowed by the brief |

## Decision

B. Answer keys are computed from dataset v1 and the reasoner's output; the
wording comes from frames and a lexicon written by hand. The 24 seed questions
are kept verbatim and used to cross-check the rules. Questions, annotations
and splits are separate files, so model input never carries an answer key.
Leakage groups are split by a salted hash inside strata, and the frozen
partitions are fingerprinted together with the dataset identity.

C stays possible later: model paraphrases could be added as a new corpus
version, with `generation_method` recording the model and the paraphrases
frozen as files. Nothing in qc-v1 depends on it.

## Consequences

- Anyone can rebuild the corpus and get identical bytes (`check`).
- A generator bug produces many wrong labels at once, but also shows up as a
  disagreement with the records or the seeds; three such disagreements were
  found and resolved in Mission 03.
- Template artifacts exist and are measured (CORPUS_QUALITY_REPORT section 3)
  instead of hidden.
- Labels are not human-validated. A review packet exists; results must say
  "against rule-derived keys" until it is used.
- The corpus is tied to dataset v1. A new dataset version needs a new corpus
  version; QC-18 refuses a mismatched pair.
