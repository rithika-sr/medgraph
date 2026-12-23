# Human review workflow

Mission 03 produced an 80-question review packet
(`data/questions/v1/review/review_packet.jsonl`: 58 dev, 13 held-out and 9
challenge rows, each with its reference answer). No human review has been
recorded: `review_log.jsonl` does not exist. Mission 04 adds a tool to run the
review without exposing protected answers. It records nothing by itself.

Code: `backend/src/medgraph/evaluation/review.py`. Tests:
`backend/tests/test_review_workflow.py`.

## Steps

1. Export the dev side for the reviewer. Dev rows only; protected rows are
   skipped by their split before they are parsed.

   ```bash
   cd backend && uv run python -m medgraph.evaluation.review export --side dev --out /path/outside/repo/dev_review.csv
   ```

   To start small (Mission 05A), export a first batch: the first 20 dev rows
   by question ID. A later batch is the full dev export; rows already in the
   log are refused on import, so nothing is counted twice.

   ```bash
   cd backend && uv run python -m medgraph.evaluation.review export --side dev --batch 20 --out /path/outside/repo/dev_batch_01.csv
   ```

2. Export the protected side only for a reviewer who does no implementation
   work. The flag is required and the output path must be outside the
   repository, so held-out and challenge answers are not left where
   development reads.

   ```bash
   cd backend && uv run python -m medgraph.evaluation.review export --side protected --protected-reviewer --out /path/outside/repo/protected_review.csv
   ```

3. The reviewer fills one mark per column and row. Leave a row blank to skip
   it.

   | Column | Values |
   |---|---|
   | `intent` | correct, incorrect |
   | `answerability` | correct, incorrect |
   | `evidence` | sufficient, insufficient |
   | `expected_claim` | correct, incorrect |
   | `uncertain` | yes (overrides the others) |
   | `notes` | required unless the verdict is agree |

4. Import the sheet. Reviewer is initials only (2 to 4 capital letters).

   ```bash
   cd backend && uv run python -m medgraph.evaluation.review import --sheet /path/outside/repo/dev_review.csv --reviewer AB
   ```

   The import validates every mark, refuses question IDs outside the packet
   and rows already logged, and appends one line per reviewed row to
   `review_log.jsonl`. It never edits the packet or the annotations.

5. Check progress. `status` reads only question IDs and splits from the
   packet, so it is safe to run during development. The review is complete
   only when every dev and protected row has a log entry and the log has no
   unknown IDs.

   ```bash
   cd backend && uv run python -m medgraph.evaluation.review status
   ```

   As of Mission 05A: 0 of 58 dev rows and 0 of 22 protected rows reviewed;
   complete is false. No review has been done, and none is reported.

## Verdicts

Marks map to the verdicts in
[`ANNOTATION_GUIDELINES.md`](../ANNOTATION_GUIDELINES.md):

| Marks | Verdict |
|---|---|
| uncertain = yes | `unclear` |
| intent or answerability incorrect | `disagree_label` |
| evidence insufficient | `disagree_evidence` |
| expected claim incorrect | `disagree_claim` |
| all correct and sufficient | `agree` |

## Rules

- A disagreement is recorded, not fixed. Changing an annotation is a separate,
  reviewed corpus change with a new benchmark fingerprint.
- No review is fabricated. Until a log exists, every report says the
  references are unreviewed.
- Protected rows are reviewed by someone who does not tune the agent. In a
  solo project that separation is procedural only.
