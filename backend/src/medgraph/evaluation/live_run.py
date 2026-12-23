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
OUT_DIR = REPO / "docs" / "evaluation" / "reliability"  # Mission 05A; Mission 04 runs stay in verification/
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


def _trace(result: dict[str, Any]) -> list[dict[str, Any]]:
    """The full tool trace without bulky results: tool, arguments, origin, outcome, evidence IDs."""
    out = []
    for t in result["trace"]:
        res = t.get("result")
        outcome = "error" if "error" in t else ("not_found" if isinstance(res, dict) and res.get("found") is False
                                               else "result")
        out.append({"tool": t["tool"], "args": t["args"], "origin": t.get("origin"), "outcome": outcome,
                    "cached": bool(t.get("cached")), "evidence_ids": t.get("evidence_ids", []),
                    "error": t.get("error")})
    return out


def run(questions: list[dict[str, Any]], ask=None, quiet: bool = False) -> list[dict[str, Any]]:
    from medgraph.agent.agent import answer
    from medgraph.corpus.kb import load_kb

    ask = ask or answer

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
            result = ask(row["text"])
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
                # Mission 05A: how the answer was produced, and what it cost.
                "route": result.get("route"),
                "question_spec": (result.get("question") or {}).get("requested"),
                "references": [{k: r.get(k) for k in ("text", "kind", "status", "entity_id", "candidates", "method")}
                               for r in (result.get("question") or {}).get("references", [])],
                "relevance": (result.get("relevance") or {}).get("status"),
                "relevance_claims": (result.get("relevance") or {}).get("claims"),
                "completeness": result.get("completeness"),
                "execution": result.get("execution"),
                "dataset_fingerprint": (result.get("dataset_identity") or {}).get("fingerprint"),
                "claims": [{**{k: c["claim"].get(k) for k in ("claim_id", "claim_type", "subject", "predicate",
                                                              "object", "direction", "scope", "evidence_refs")},
                            "status": c["status"], "provenance": c.get("evidence_provenance"),
                            "citation_repair": c.get("citation_repair")} for c in result["claims"]],
                "trace": _trace(result),
            })
            if "relevant_ids" in row:  # the regression suite: IDs the answer must and must not name
                named = set(_ids(result["answer"]))
                record["relevant_ids_named"] = sorted(set(row["relevant_ids"]) & named)
                record["relevant_ids_missing"] = sorted(set(row["relevant_ids"]) - named)
                record["forbidden_ids_named"] = sorted(set(row.get("forbidden_ids", ())) & named)
        out.append(record)
        if quiet:
            continue
        print(f"{row['question_id']} {record.get('response_status', 'ERROR'):22} "
              f"match={record.get('behavior_match')} {seconds:5}s {row['text'][:60]}", flush=True)
    return out


def _ids(text: str) -> list[str]:
    import re

    return re.findall(r"\b[A-Z]{2,5}-\d{3,4}\b", text or "")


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
        # Mission 05A
        "routes": dict(Counter((r.get("route") or {}).get("name", "none") for r in done)),
        "deterministic": sum(1 for r in done if (r.get("route") or {}).get("kind") == "deterministic"),
        "model_assisted": sum(1 for r in done if (r.get("route") or {}).get("kind") == "model"),
        "relevance": dict(Counter(r.get("relevance") for r in done)),
        "completeness": dict(Counter((r.get("completeness") or {}).get("status") for r in done)),
        "model_calls": sum((r.get("execution") or {}).get("model_calls", 0) for r in done),
        "source_queries": sum((r.get("execution") or {}).get("source_queries", 0) for r in done),
        "cached_tool_calls": sum((r.get("execution") or {}).get("cached_tool_calls", 0) for r in done),
        "deadline_reached": sum(1 for r in done if (r.get("execution") or {}).get("deadline_reached")),
        "median_total_ms": round(statistics.median(t), 1) if (t := [
            r["execution"]["total_ms"] for r in done if r.get("execution")]) else None,
    }


def run_config(records: list[dict[str, Any]]) -> dict[str, Any]:
    """What a run depended on: model settings, agent limits, code commit and the dataset it read.

    Call it with no records before the run (the commit and working-tree state the run starts from),
    then add the dataset fingerprints the answers carried.
    """
    import inspect
    import subprocess
    from urllib.parse import urlparse

    from medgraph.agent.agent import LLMConfig, answer

    defaults = {k: v.default for k, v in inspect.signature(answer).parameters.items()
                if v.default is not inspect.Parameter.empty}
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                cwd=REPO, check=False).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", "backend/src", "data"], capture_output=True,
                                    text=True, cwd=REPO, check=False).stdout.strip())
    except OSError:
        commit, dirty = "", False
    config = LLMConfig.from_env()
    fingerprints = sorted({r.get("dataset_fingerprint") or "" for r in records} - {""})
    return {"model": config.model, "endpoint_host": urlparse(config.base_url).hostname, "temperature": 0,
            "max_steps": defaults.get("max_steps"), "deadline_s": defaults.get("deadline_s"),
            "citation_policy": defaults.get("citation_policy"),
            "commit": commit, "uncommitted_source_changes": dirty, "dataset_fingerprints": fingerprints}


def main() -> None:
    """Run the 26 selected dev questions, or with --suite regression the Mission 05A regression suite.

    --write saves the report and refuses to replace an existing one; --out DIR picks the folder;
    --tag NAME adds a suffix for repeat runs. --no-route sends every
    question to the model-assisted path, to measure that path on its own (tag "model_only").
    """
    from medgraph.agent.agent import LLMConfig
    from medgraph.evaluation.reliability import REGRESSION, regression_rows

    source = os.environ.get("MEDGRAPH_SOURCE", "snowflake")
    label = f"{source}+live model"
    argv = sys.argv[1:]
    tag = argv[argv.index("--tag") + 1] if "--tag" in argv else ""
    suite = argv[argv.index("--suite") + 1] if "--suite" in argv else "dev"
    if suite == "regression":
        questions = regression_rows()
        selection = f"regression suite ({len(REGRESSION)} questions: RG-01 to RG-20 written for Mission 05A, RG-21 on for Mission 05)"
    else:
        questions = select(load_dev())
        selection = f"first {PER_CLASS} dev questions per answerability class, by question_id"
    no_route = "--no-route" in argv
    if no_route:
        from functools import partial

        from medgraph.agent.agent import answer

        tag = tag or "model_only"
        selection += "; routing off: every question on the model-assisted path"
    config = {**run_config([]), "route": not no_route}  # before the run: the code it starts with
    started = time.monotonic()
    records = run(questions, ask=partial(answer, route=False) if no_route else None)
    config["dataset_fingerprints"] = run_config(records)["dataset_fingerprints"]
    report = {"kind": label, "model": LLMConfig.from_env().model, "suite": suite, "selection": selection,
              "config": config,
              "wall_seconds": round(time.monotonic() - started, 1),
              "summary": summarize(records), "records": records}
    print(json.dumps(report["summary"], indent=1))
    if "--write" in argv:
        out_dir = Path(argv[argv.index("--out") + 1]) if "--out" in argv else OUT_DIR
        name = f"live_{suite}_run_{source}" + (f"_{tag}" if tag else "") + ".json"
        out_dir.mkdir(parents=True, exist_ok=True)
        with open(out_dir / name, "x", encoding="utf-8") as f:  # never overwrite an earlier run
            f.write(json.dumps(report, indent=1, default=str) + "\n")


if __name__ == "__main__":
    main()
