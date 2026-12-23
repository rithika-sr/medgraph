"""Human review of the 80-question packet, split so test-side answers stay protected.

The packet (data/questions/v1/review/review_packet.jsonl) holds 58 dev rows and
22 held-out or challenge rows, each with its reference answer. This tool
exports one side at a time to a spreadsheet-friendly CSV with empty mark
columns, and imports a completed sheet into review/review_log.jsonl in the
format the annotation guidelines define. It never edits the packet or the
annotations, and it records no review by itself.

- ``export --side dev``: dev rows only. Protected rows are skipped by their
  split before they are parsed. Safe for development work.
- ``export --side protected``: held-out and challenge rows, for a separate
  reviewer only. Needs ``--protected-reviewer`` and a path outside the
  repository, so the answers are not left where implementation work reads.
- ``export --side dev --batch N``: the first N rows by question ID, so a
  review can start with a small batch.
- ``export --side dev --ids FILE``: the dev rows named in FILE (one question ID
  per line, ``#`` comments allowed), for a chosen batch such as the Mission 05
  checkpoint. An ID that is not a dev row of the packet is refused.
- ``import --sheet PATH --reviewer INITIALS``: validates the marks and appends
  one log line per reviewed row.
- ``status``: how many packet rows are reviewed, per side, and whether the
  review is complete. It reads only question IDs and splits from the packet.

Marks per row (one value each; leave a row blank to skip it):
  intent: correct | incorrect
  answerability: correct | incorrect
  evidence: sufficient | insufficient
  expected_claim: correct | incorrect
  uncertain: yes (overrides the others: verdict "unclear")
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

from medgraph.evaluation.dev_eval import REPO

PACKET = REPO / "data" / "questions" / "v1" / "review" / "review_packet.jsonl"
LOG = REPO / "data" / "questions" / "v1" / "review" / "review_log.jsonl"
PROTECTED = ("heldout", "challenge")
SHOWN = ("question_id", "split", "intent_id", "answerability", "expected_response_behavior", "text",
         "reference_answer", "required_evidence", "hard_negatives")
MARKS = {
    "intent": ("correct", "incorrect"),
    "answerability": ("correct", "incorrect"),
    "evidence": ("sufficient", "insufficient"),
    "expected_claim": ("correct", "incorrect"),
}
_SPLIT = re.compile(r'"split":\s*"([^"]+)"')
_QID = re.compile(r'"question_id":\s*"([^"]+)"')
_INITIALS = re.compile(r"^[A-Z]{2,4}$")


class ReviewError(ValueError):
    pass


def packet_rows(side: str, packet: Path = PACKET) -> list[dict[str, Any]]:
    wanted = ("dev",) if side == "dev" else PROTECTED
    rows = []
    for line in packet.read_text(encoding="utf-8").splitlines():
        m = _SPLIT.search(line)
        if m and m.group(1) in wanted:
            rows.append(json.loads(line))
    return rows


def read_ids(path: Path) -> list[str]:
    ids = [line.split("#", 1)[0].strip() for line in path.read_text(encoding="utf-8").splitlines()]
    return [i for i in ids if i]


def export(side: str, out: Path, *, protected_reviewer: bool = False, packet: Path = PACKET,
           batch: int | None = None, ids: list[str] | None = None) -> int:
    if side not in ("dev", "protected"):
        raise ReviewError("side must be dev or protected")
    out = out.resolve()
    if side == "protected":
        if not protected_reviewer:
            raise ReviewError("protected rows are for a separate reviewer: pass --protected-reviewer")
        if REPO.resolve() in out.parents:
            raise ReviewError("write the protected sheet outside the repository")
    rows = packet_rows(side, packet)
    if ids is not None:
        if side != "dev":
            raise ReviewError("a chosen batch is for dev rows only")
        by_id = {r["question_id"]: r for r in rows}
        unknown = [i for i in ids if i not in by_id]
        if unknown or not ids:
            raise ReviewError(f"not dev rows of the review packet: {', '.join(unknown) or 'no IDs given'}")
        rows = [by_id[i] for i in dict.fromkeys(ids)]
    if batch is not None:
        if batch < 1:
            raise ReviewError("batch must be at least 1")
        rows = sorted(rows, key=lambda r: r["question_id"])[:batch]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(list(SHOWN) + list(MARKS) + ["uncertain", "notes"])
        for row in rows:
            shown = [json.dumps(row[k]) if isinstance(row[k], list) else row[k] for k in SHOWN]
            writer.writerow(shown + [""] * (len(MARKS) + 2))
    return len(rows)


def verdict(marks: dict[str, str]) -> str:
    """The guidelines' verdict for one row of marks."""
    if marks.get("uncertain", "").strip().lower() == "yes":
        return "unclear"
    for key, allowed in MARKS.items():
        if marks.get(key, "").strip().lower() not in allowed:
            raise ReviewError(f"{key} must be one of {', '.join(allowed)} (or mark the row uncertain)")
    if marks["intent"] == "incorrect" or marks["answerability"] == "incorrect":
        return "disagree_label"
    if marks["evidence"] == "insufficient":
        return "disagree_evidence"
    if marks["expected_claim"] == "incorrect":
        return "disagree_claim"
    return "agree"


def import_sheet(sheet: Path, reviewer: str, log: Path = LOG, packet: Path = PACKET) -> int:
    if not _INITIALS.match(reviewer):
        raise ReviewError("reviewer must be 2 to 4 capital letters (initials only, no personal data)")
    known = {json.loads(line)["question_id"] for line in packet.read_text(encoding="utf-8").splitlines()}
    logged = set()
    if log.exists():
        logged = {json.loads(line)["question_id"] for line in log.read_text(encoding="utf-8").splitlines() if line}
    entries = []
    with sheet.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            marks = {k: (row.get(k) or "").strip().lower() for k in [*MARKS, "uncertain"]}
            if not any(marks.values()):
                continue  # not reviewed yet
            qid = row["question_id"]
            if qid not in known:
                raise ReviewError(f"{qid} is not in the review packet")
            if qid in logged:
                raise ReviewError(f"{qid} is already in the review log")
            v = verdict(marks)
            notes = (row.get("notes") or "").strip()
            if v != "agree" and not notes:
                raise ReviewError(f"{qid}: a note is required for verdict {v}")
            entries.append({"question_id": qid, "reviewer": reviewer, "verdict": v, "notes": notes or None,
                            "marks": {k: marks[k] for k in MARKS if marks[k]}})
    with log.open("a", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e, sort_keys=True) + "\n")
    return len(entries)


def status(log: Path = LOG, packet: Path = PACKET) -> dict[str, Any]:
    """Review progress per side. Reads only IDs and splits, never protected answers."""
    sides: dict[str, set[str]] = {"dev": set(), "protected": set()}
    for line in packet.read_text(encoding="utf-8").splitlines():
        qid, split = _QID.search(line), _SPLIT.search(line)
        if qid and split:
            sides["protected" if split.group(1) in PROTECTED else "dev"].add(qid.group(1))
    entries = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line] \
        if log.exists() else []
    reviewed = {e["question_id"] for e in entries}
    unknown = sorted(reviewed - sides["dev"] - sides["protected"])
    out: dict[str, Any] = {}
    for side, ids in sides.items():
        out[side] = {"rows": len(ids), "reviewed": len(ids & reviewed), "missing": len(ids - reviewed)}
    verdicts: dict[str, int] = {}
    for e in entries:
        verdicts[e["verdict"]] = verdicts.get(e["verdict"], 0) + 1
    out["verdicts"] = dict(sorted(verdicts.items()))
    out["unknown_ids"] = unknown
    out["complete"] = not unknown and all(v["missing"] == 0 for k, v in out.items() if k in sides)
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m medgraph.evaluation.review")
    sub = parser.add_subparsers(dest="command", required=True)
    ex = sub.add_parser("export")
    ex.add_argument("--side", choices=("dev", "protected"), required=True)
    ex.add_argument("--out", type=Path, required=True)
    ex.add_argument("--protected-reviewer", action="store_true")
    ex.add_argument("--batch", type=int, default=None, help="only the first N rows by question ID")
    ex.add_argument("--ids", type=Path, default=None, help="only the dev rows listed in this file")
    im = sub.add_parser("import")
    im.add_argument("--sheet", type=Path, required=True)
    im.add_argument("--reviewer", required=True)
    sub.add_parser("status")
    args = parser.parse_args(argv)
    if args.command == "export":
        n = export(args.side, args.out, protected_reviewer=args.protected_reviewer, batch=args.batch,
                   ids=read_ids(args.ids) if args.ids else None)
        print(f"wrote {n} rows to {args.out}")
    elif args.command == "status":
        print(json.dumps(status(), indent=1))
    else:
        print(f"logged {import_sheet(args.sheet, args.reviewer)} reviewed rows to {LOG}")


if __name__ == "__main__":
    main()
