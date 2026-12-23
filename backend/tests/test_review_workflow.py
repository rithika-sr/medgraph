"""Human-review workflow: per-side export and validated import. No review is performed here."""

import csv
import json

import pytest

from medgraph.evaluation import review


def test_dev_export_contains_dev_rows_only(tmp_path):
    out = tmp_path / "dev.csv"
    assert review.export("dev", out) == 58
    rows = list(csv.DictReader(out.open()))
    assert {r["split"] for r in rows} == {"dev"}
    assert all(r[m] == "" for r in rows for m in review.MARKS)


def test_protected_export_needs_the_flag_and_a_path_outside_the_repo(tmp_path):
    with pytest.raises(review.ReviewError):
        review.export("protected", tmp_path / "p.csv")
    with pytest.raises(review.ReviewError):
        review.export("protected", review.REPO / "p.csv", protected_reviewer=True)
    assert review.export("protected", tmp_path / "p.csv", protected_reviewer=True) == 22


@pytest.mark.parametrize("marks, expected", [
    ({"intent": "correct", "answerability": "correct", "evidence": "sufficient", "expected_claim": "correct"}, "agree"),
    ({"intent": "incorrect", "answerability": "correct", "evidence": "sufficient", "expected_claim": "correct"},
     "disagree_label"),
    ({"intent": "correct", "answerability": "correct", "evidence": "insufficient", "expected_claim": "correct"},
     "disagree_evidence"),
    ({"intent": "correct", "answerability": "correct", "evidence": "sufficient", "expected_claim": "incorrect"},
     "disagree_claim"),
    ({"uncertain": "yes"}, "unclear"),
])
def test_marks_map_to_the_guideline_verdicts(marks, expected):
    assert review.verdict(marks) == expected


def test_import_validates_and_appends_without_touching_the_packet(tmp_path):
    before = review.PACKET.read_bytes()
    sheet = tmp_path / "dev.csv"
    review.export("dev", sheet)
    rows = list(csv.DictReader(sheet.open()))
    rows[0].update(intent="correct", answerability="correct", evidence="sufficient", expected_claim="correct")
    rows[1].update(uncertain="yes", notes="evidence unclear")
    with sheet.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    log = tmp_path / "review_log.jsonl"
    assert review.import_sheet(sheet, "AB", log) == 2
    entries = [json.loads(line) for line in log.read_text().splitlines()]
    assert [e["verdict"] for e in entries] == ["agree", "unclear"]
    with pytest.raises(review.ReviewError, match="already"):
        review.import_sheet(sheet, "AB", log)
    with pytest.raises(review.ReviewError, match="initials"):
        review.import_sheet(sheet, "alice", tmp_path / "other.jsonl")
    assert review.PACKET.read_bytes() == before
    assert not review.LOG.exists()
