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


def test_first_batch_is_the_first_dev_rows_by_id(tmp_path):
    out = tmp_path / "batch.csv"
    assert review.export("dev", out, batch=10) == 10
    ids = [r["question_id"] for r in csv.DictReader(out.open())]
    assert ids == sorted(r["question_id"] for r in review.packet_rows("dev"))[:10]
    assert all(r["split"] == "dev" for r in csv.DictReader(out.open()))
    with pytest.raises(review.ReviewError, match="at least 1"):
        review.export("dev", out, batch=0)


def test_a_chosen_batch_exports_only_the_listed_dev_rows_in_order(tmp_path):
    out, listed = tmp_path / "batch.csv", tmp_path / "ids.txt"
    dev = sorted(r["question_id"] for r in review.packet_rows("dev"))
    listed.write_text(f"# chosen\n{dev[5]}\n{dev[1]}  # a note\n\n{dev[5]}\n", encoding="utf-8")
    assert review.export("dev", out, ids=review.read_ids(listed)) == 2
    assert [r["question_id"] for r in csv.DictReader(out.open())] == [dev[5], dev[1]]
    with pytest.raises(review.ReviewError, match="not dev rows"):
        review.export("dev", out, ids=["QC-99999"])
    with pytest.raises(review.ReviewError, match="dev rows only"):
        review.export("protected", tmp_path / "x.csv", ids=[dev[0]], protected_reviewer=True)


def test_status_counts_progress_and_is_complete_only_when_every_row_is_reviewed(tmp_path):
    log = tmp_path / "review_log.jsonl"
    empty = review.status(log)
    assert empty["dev"] == {"rows": 58, "reviewed": 0, "missing": 58}
    assert empty["protected"]["rows"] == 22 and empty["complete"] is False
    dev_ids = sorted(r["question_id"] for r in review.packet_rows("dev"))
    log.write_text(json.dumps({"question_id": dev_ids[0], "verdict": "agree"}) + "\n"
                   + json.dumps({"question_id": "QC-99999", "verdict": "agree"}) + "\n")
    s = review.status(log)
    assert s["dev"]["reviewed"] == 1 and s["unknown_ids"] == ["QC-99999"] and s["complete"] is False
