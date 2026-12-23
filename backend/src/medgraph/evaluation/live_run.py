"""Live run of the agent on predefined dev questions (local model, no download).

Selection rule, fixed before the run: dev questions sorted by question_id, the
first ``PER_CLASS`` of each answerability class. Every outcome is recorded,
including errors and timeouts. Results are labelled by source:
"offline+live model" or "snowflake+live model".

Behaviour expected per annotation (Mission 03 ``expected_response_behavior``)
is mapped to the response statuses that count as a match in ``ACCEPTABLE``.
Answer-key coverage counts eligible answer-key claims (dev_eval.classify) that
appear among the response's supported claims.

Run from backend/ with Ollama running:
  MEDGRAPH_SOURCE=offline uv run python -m medgraph.evaluation.live_run --write
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from medgraph.agent.agent import MAX_STEPS
from medgraph.evaluation.dev_eval import REPO, classify, load_dev, question_class

PER_CLASS = 4
OUT_DIR = REPO / "docs" / "evaluation" / "verification"
ACCEPTABLE: dict[str, set[str]] = {
    "answer_with_citations": {"answered"},
    "answer_and_correct_premise": {"answered", "partially_answered"},
    "report_superseded_and_give_current": {"answered", "partially_answered"},
    "answer_partially_and_state_gap": {"answered", "partially_answered"},
    "state_no_documentation": {"insufficient_evidence", "answered"},
    "state_entity_not_found": {"not_found"},
    "decline_out_of_scope": {"out_of_scope"},
    "ask_clarifying_question": {"clarification_needed"},
}


def select(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_class: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in sorted(rows, key=lambda r: r["question_id"]):
        by_class[row["answerability"]].append(row)
    return [r for cls in sorted(by_class) for r in by_class[cls][:PER_CLASS]]


def _key(claim: dict[str, Any]) -> tuple:
    from medgraph.verification.verifier import norm_predicate

    obj = claim.get("object", claim.get("value", claim.get("text", claim.get("items"))))
    if isinstance(obj, list):
        obj = tuple(sorted(obj))
    pred = claim.get("predicate") or claim.get("field") or claim.get("section")
    if claim.get("type", claim.get("claim_type")) in ("relationship", "no_relationship"):
        pred = norm_predicate(pred)
    return (claim.get("type", claim.get("claim_type")), claim.get("subject"), pred,
            str(obj).strip().rstrip(".") if obj is not None else None)


def _leaks(result: dict[str, Any]) -> int:
    """Withheld claims whose object text appears in the answer but in no supported claim (should be 0)."""
    supported_text = " ".join(str(c.get("rendered") or "") for c in result["claims"] if c["status"] == "supported")
    count = 0
    for c in result["claims"]:
        obj = c["claim"].get("object")
        if c["status"] != "supported" and isinstance(obj, str) and len(obj) > 3:
            if obj in result["answer"] and obj not in supported_text:
                count += 1
    return count


def run(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from medgraph.agent.agent import answer
    from medgraph.corpus.kb import load_kb

    kb = load_kb()
    out = []
    for row in questions:
        expected_keys = []
        for c in row["expected_structured_claims"]:
            cls, mapped = classify(c, kb)
            if mapped is not None and cls != "revision_change_policy":
                expected_keys.append(_key(mapped))
        started = time.monotonic()
        try:
            result = answer(row["text"])
            error = None
        except Exception as exc:  # noqa: BLE001 - every outcome is recorded
            result, error = None, f"{type(exc).__name__}: {exc}"
        seconds = round(time.monotonic() - started, 1)
        record: dict[str, Any] = {
            "question_id": row["question_id"], "question": row["text"], "answerability": row["answerability"],
            "intent_id": row["intent_id"], "expected_behavior": row["expected_response_behavior"],
            "capability": question_class(row, kb),
            "seconds": seconds, "error": error,
        }
        if result is not None:
            supported = [c["claim"] for c in result["claims"] if c["status"] == "supported"]
            got = {_key(c) for c in supported}
            record.update({
                "response_status": result["response_status"],
                "behavior_match": result["response_status"] in ACCEPTABLE[row["expected_response_behavior"]],
                "answer": result["answer"],
                "claim_statuses": [c["status"] for c in result["claims"]],
                "steps": result["steps"], "tool_calls": [t["tool"] for t in result["trace"]],
                "answer_key_claims": len(expected_keys),
                "answer_key_covered": sum(1 for k in expected_keys if k in got),
                "model_draft": result.get("model_draft"),
                "run": result.get("run"),
                "unsupported_in_answer": _leaks(result),
            })
        out.append(record)
        print(f"{row['question_id']} {record.get('response_status', 'ERROR'):22} "
              f"match={record.get('behavior_match')} {seconds:5}s {row['text'][:60]}", flush=True)
    return out


def summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    done = [r for r in records if r["error"] is None]
    statuses = Counter(s for r in done for s in r["claim_statuses"])
    return {
        "questions": len(records),
        "errors": len(records) - len(done),
        "behavior_match": sum(r["behavior_match"] for r in done),
        "by_answerability": {
            a: {"n": sum(1 for r in records if r["answerability"] == a),
                "behavior_match": sum(1 for r in done if r["answerability"] == a and r["behavior_match"])}
            for a in sorted({r["answerability"] for r in records})},
        "response_status": dict(Counter(r["response_status"] for r in done)),
        "claims_proposed": sum(statuses.values()),
        "claim_status": dict(statuses),
        "answer_key_claims": sum(r["answer_key_claims"] for r in done),
        "answer_key_covered": sum(r["answer_key_covered"] for r in done),
        "median_seconds": round(statistics.median(r["seconds"] for r in records), 2) if records else None,
        "max_seconds": max((r["seconds"] for r in records), default=None),
        "median_verification_ms": round(statistics.median(ms), 3) if (ms := [
            r["run"]["verification_ms"] for r in done if r.get("run")]) else None,
        "tool_calls": sum(len(r["tool_calls"]) for r in done),
        "tool_errors": sum((r.get("run") or {}).get("tool_errors", 0) for r in done),
        "runs_at_step_limit": sum(1 for r in done if r["steps"] >= MAX_STEPS and not (r.get("run") or {}).get("plan_parsed")),
        "repairs_used": sum(1 for r in done if (r.get("run") or {}).get("repair_used")),
        "plans_unparsed": sum(1 for r in done if not (r.get("run") or {}).get("plan_parsed", True)),
        "unsupported_in_answer": sum(r.get("unsupported_in_answer", 0) for r in done),
        "max_steps_used": max((r["steps"] for r in done), default=None),
    }


def main() -> None:
    from medgraph.agent.agent import LLMConfig

    source = os.environ.get("MEDGRAPH_SOURCE", "snowflake")
    label = f"{source}+live model"
    questions = select(load_dev())
    records = run(questions)
    report = {"kind": label, "model": LLMConfig.from_env().model, "selection": f"first {PER_CLASS} dev questions "
              "per answerability class, by question_id", "summary": summarize(records), "records": records}
    print(json.dumps(report["summary"], indent=1))
    if "--write" in sys.argv:
        path = OUT_DIR / f"live_dev_run_{source}.json"
        path.write_text(json.dumps(report, indent=1, default=str) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
