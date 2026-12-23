# Review batches

Status: **no row has been reviewed.** Nothing here is a human judgment yet.

## Batch 1 (Mission 05 checkpoint)

- Sheet: `m05_batch1.csv`, 18 dev rows of the review packet.
- Chosen rows and why: `m05_batch1_ids.txt`. The batch covers every
  answerability class and the cases Mission 05 found hardest:
  - premise corrections (QC-00199, QC-00203);
  - part names read from scattered words (QC-00048, QC-00021);
  - a missing part on the "ultrasound cart" (QC-00476);
  - article against procedure at rank 1 (QC-00197);
  - superseded-only advice (QC-00440).
- Dev rows only. Held-out and challenge rows are not in this folder and are
  for a separate reviewer (`export --side protected`).

Regenerate the sheet (from `backend/`):

```bash
uv run --offline python -m medgraph.evaluation.review export --side dev --ids ../data/questions/v1/review/batches/m05_batch1_ids.txt --out ../data/questions/v1/review/batches/m05_batch1.csv
```

## How to review a row

Open the CSV in a spreadsheet. Each row shows the question, its labels
(`intent_id`, `answerability`, `expected_response_behavior`), the
`reference_answer`, the `required_evidence` (a list of sets: every set is
needed, any one member of a set is enough) and the `hard_negatives`. Check
the evidence against the dataset: the Explore and document pages of the web
app, or `data/` and `docs/evaluation/QUESTION_CORPUS.md`.

Fill one value in each mark column:

| Column | Values | Question to answer |
| --- | --- | --- |
| `intent` | correct, incorrect | Does `intent_id` describe what the question asks? |
| `answerability` | correct, incorrect | Is the class right, given what the dataset contains? |
| `evidence` | sufficient, insufficient | Do the required evidence items, and only those, support the reference answer? |
| `expected_claim` | correct, incorrect | Is the reference answer right and complete for this dataset? |
| `uncertain` | yes, or blank | Mark `yes` when you cannot decide. It overrides the other marks |
| `notes` | free text | Required for anything other than all-correct. No personal data |

Leave a row's marks empty to skip it. The rules behind the labels are in
`docs/evaluation/ANNOTATION_GUIDELINES.md`.

## Import and check

From `backend/`, with your initials (2 to 4 capital letters):

```bash
uv run --offline python -m medgraph.evaluation.review import --sheet ../data/questions/v1/review/batches/m05_batch1.csv --reviewer XY
```

```bash
uv run --offline python -m medgraph.evaluation.review status
```

`import` validates every mark, needs a note for every disagreement, refuses
a row already logged, and appends to `review_log.jsonl`. It never edits the
packet or the annotations. `status` reports how many rows are reviewed per
side and the verdict counts.
