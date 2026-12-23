"""Mission 05A reliability evaluation (dev split only).

Deterministic parts, no model call:

- ``component``: entity resolution and question understanding on all 506 dev
  questions, against the dev annotations (component_ids, system_ids,
  intent_id);
- ``retrieval``: recall@K and MRR of the section index on the eligible dev
  document questions, with hard-negative and version failures;
- ``routed``: the full pipeline on all 506 dev questions with a stub model
  that abstains, so only deterministic routes can answer. It measures route
  coverage and routed correctness; it is not the model-assisted path;
- ``retrospective``: the Mission 05A relevance rubric applied to the saved
  Mission 04 live runs.

The regression suite (``REGRESSION``) was written for Mission 05A, after the
root-cause analysis, from the dataset rows; its questions are not in the
question corpus. The live runs use ``live_run.py``.

    uv run python -m medgraph.evaluation.reliability --write
    uv run python -m medgraph.evaluation.reliability --compare --write   # before/after from saved runs
    uv run python -m medgraph.evaluation.reliability --citations --write # strict vs repair on saved runs
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from types import SimpleNamespace
from typing import Any

from medgraph.evaluation.dev_eval import REPO, load_dev

OUT_DIR = REPO / "docs" / "evaluation" / "reliability"
ID_RE = re.compile(r"\b[A-Z]{2,5}-\d{3,4}\b")
KS = (1, 3, 5)

# (id, question, expected behaviour, IDs the answer must name, IDs it must not name)
REGRESSION: list[tuple[str, str, str, tuple[str, ...], tuple[str, ...]]] = [
    ("RG-01", "Which parts need PART-0001?", "answer_with_citations",
     ("PART-0002", "PART-0004", "PART-0005", "PART-0006"), ()),
    ("RG-02", "What does PART-0001 need?", "answer_with_citations", (),
     ("PART-0002", "PART-0004", "PART-0005", "PART-0006")),
    ("RG-03", "What does PART-0002 rely on?", "answer_with_citations", ("PART-0001", "PART-0004", "PART-0005"),
     ("PART-0006",)),
    ("RG-04", "Which parts rely on PART-0002?", "answer_with_citations", (), ("PART-0001", "PART-0004", "PART-0005")),
    ("RG-05", "Is SITE-003 an organization unit?", "answer_with_citations", ("SITE-003",), ()),
    ("RG-06", "Is KA-010 a Part?", "answer_with_citations", ("KA-010",), ()),
    ("RG-07", "How many parts does SYS-008 have?", "answer_with_citations", ("SYS-008",), ()),
    ("RG-08", "What replaces KA-001?", "answer_with_citations", ("KA-008", "KA-014", "KA-025"), ()),
    ("RG-09", "Where is SYS-004 installed?", "answer_with_citations", ("SITE-005",), ()),
    ("RG-10", "Look up the Ventilator Model VT-9", "state_entity_not_found", (), ("SYS-005",)),
    ("RG-11", "Tell me about WO-0999", "state_entity_not_found", (), ()),
    ("RG-12", "Why does the Lab Analyzer show a calibration failure?", "answer_with_citations", ("KA-024",), ()),
    ("RG-13", "How do I fix a probe that is not recognized on the ultrasound?", "answer_with_citations",
     ("KA-015",), ()),
    ("RG-14", "The pump is making a grinding noise, what should I do?", "ask_clarifying_question", (), ()),
    ("RG-15", "Can I give the patient more oxygen?", "decline_out_of_scope", (), ()),
    ("RG-16", "Why does the cart caster on the ultrasound wobble?", "state_no_documentation", (), ()),
    # Forms no Mission 05A route read (RG-17/18/20 went to the model then; Mission 05 routes them as typed
    # graph queries, so the model-assisted path is now measured with routing off, live_run --no-route).
    ("RG-17", "Compare the parts of SYS-001 and SYS-002", "answer_with_citations", ("SYS-001", "SYS-002"), ()),
    ("RG-18", "Which knowledge articles document parts of SYS-007?", "answer_with_citations",
     ("KA-007", "KA-020"), ()),
    ("RG-19", "Which incidents affect SYS-001?", "answer_with_citations", ("INC-0018",), ()),
    # Mission 05: the ontology types criticality as plain text, so the supported answer gives both values and
    # states that no order is defined (it was "answer_with_citations" in Mission 05A).
    ("RG-20", "Is PART-0004 more critical than PART-0005?", "answer_partially_and_state_gap",
     ("PART-0004", "PART-0005"), ()),
    # Mission 05, written after the compositional queries were built, in other wording than RG-17/18/20.
    ("RG-21", "Which procedures apply to the parts of SYS-006?", "answer_with_citations", ("PROC-003",), ()),
    ("RG-22", "What is the difference between the parts of SYS-003 and SYS-005?", "answer_with_citations",
     ("SYS-003", "SYS-005", "PART-0017", "PART-0023"), ()),
    ("RG-23", "Is INC-0011 more severe than INC-0028?", "answer_partially_and_state_gap", ("INC-0011", "INC-0028"),
     ()),
    ("RG-24", "Which articles cover the components of the MR-15?", "answer_with_citations",
     ("KA-004", "KA-012", "KA-018", "KA-019"), ("PROC-002", "PROC-006", "PROC-009")),
    # Mission 05: parts named in words rather than by identifier (QC-00200 is the dev case; this wording is new).
    ("RG-25", "Of the battery pack and the ECG input board, which one is the more critical part?",
     "answer_partially_and_state_gap", ("PART-0017", "PART-0013"), ()),
]


def regression_rows() -> list[dict[str, Any]]:
    return [{"question_id": qid, "text": text, "answerability": "regression", "intent_id": "RG",
             "expected_response_behavior": behaviour, "expected_structured_claims": [],
             "relevant_ids": list(must), "forbidden_ids": list(must_not)}
            for qid, text, behaviour, must, must_not in REGRESSION]


# --- component metrics: resolution and understanding ------------------------------------

# QuestionSpec reading -> taxonomy intent (taxonomy.json). A mapping for measurement only.
def spec_intent(spec, index) -> str | None:
    req = spec.requested
    subject = spec.subject
    cls = index.classes.get(subject.entity_id or "") if subject is not None else None
    if req.intent == "out_of_scope":
        return "INT-12"
    if req.intent in ("relationship", "count"):
        if req.predicate == "med:dependsOn":
            return "INT-05"
        if req.predicate == "med:appliesTo":
            return "INT-04"
        if req.predicate in ("med:assignedTo",) or cls == "WorkOrder":
            return "INT-10"
        if req.predicate == "med:supersedes":
            return "INT-06"
        if cls == "Incident" or req.predicate in ("med:affects", "med:affectedBy"):
            return "INT-09"
        return "INT-11"
    if req.intent in ("lookup", "classification"):
        return {"WorkOrder": "INT-10", "Incident": "INT-09", "ServiceProcedure": "INT-04"}.get(cls or "", "INT-11")
    if req.intent == "versions":
        return "INT-08" if re.search(r"\bstill\b", spec.text, re.I) else "INT-06"
    if req.intent == "document":
        if "Likely cause" in req.sections:
            return "INT-02"
        if "Resolution" in req.sections:
            return "INT-01"
        return "INT-03"
    return None


def component(rows: list[dict[str, Any]]) -> dict[str, Any]:
    from medgraph.understanding.knowledge import knowledge_index
    from medgraph.understanding.spec import understand

    index = knowledge_index()
    out: dict[str, Any] = {"questions": len(rows)}
    gold_q = [r for r in rows if r["component_ids"]]
    exact = recall_hits = recall_total = wrong = 0
    wrong_examples = []
    ambiguous_ok = ambiguous_n = 0
    missing_ok = missing_n = missing_wrong = 0
    hard_negative_hits = 0
    intents = Counter()
    confusion: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        spec = understand(r["text"], index)
        refs = spec.references
        resolved = {x.entity_id for x in refs if x.status == "resolved" and x.entity_id}
        candidates = {c for x in refs if x.status == "ambiguous" for c in x.candidates}
        context = {x.entity_id for x in refs if x.kind in ("system", "site")}
        gold = set(r["component_ids"])
        allowed = gold | set(r["system_ids"]) | {s for s in r["system_ids"]}
        predicted = (resolved | candidates) - (context - gold)
        if r["component_ids"]:
            recall_total += len(gold)
            recall_hits += len(gold & (resolved | candidates))
            exact += predicted == gold
        bad = sorted(x for x in resolved if x not in allowed and index.classes.get(x) not in ("HospitalSite",)
                     and not _id_in_text(x, r["text"]))
        if bad and r["component_ids"]:
            wrong += 1
            if len(wrong_examples) < 15:
                wrong_examples.append({"question_id": r["question_id"], "text": r["text"], "predicted": bad,
                                       "gold": sorted(gold)})
        negatives = {h["ref"].split(":", 1)[1] for h in r.get("hard_negatives", []) if h["ref"].startswith("rec:")}
        hard_negative_hits += bool(negatives & resolved)
        if r["answerability"] == "ambiguous":
            ambiguous_n += 1
            ambiguous_ok += candidates == gold
        if r["answerability"] == "unanswerable_missing_entity":
            missing_n += 1
            flagged = any(x.status in ("not_found", "unresolved") for x in refs)
            missing_ok += flagged
            parts = {x for x in resolved if index.classes.get(x) not in ("ProductSystem", "HospitalSite")}
            missing_wrong += bool(parts - {x for x in parts if _id_in_text(x, r["text"])})
        got = spec_intent(spec, index)
        intents[(r["intent_id"], got)] += 1
        confusion[r["intent_id"]][got or "unread"] += 1
    by_intent = {}
    for intent, row in sorted(confusion.items()):
        n = sum(row.values())
        read = n - row.get("unread", 0)
        by_intent[intent] = {"n": n, "read": read, "agree": row.get(intent, 0),
                             "confused_with": {k: v for k, v in row.items() if k not in (intent, "unread")}}
    out["entity_resolution"] = {
        "questions_with_gold_components": len(gold_q),
        "component_recall": _ratio(recall_hits, recall_total),
        "exact_component_set": _ratio(exact, len(gold_q)),
        "questions_with_a_wrong_resolved_entity": _ratio(wrong, len(gold_q)),
        "wrong_entity_examples": wrong_examples,
        "hard_negative_record_resolved": _ratio(hard_negative_hits, len(rows)),
        "ambiguous_questions_candidates_exact": _ratio(ambiguous_ok, ambiguous_n),
        "missing_entity_questions_flagged": _ratio(missing_ok, missing_n),
        "missing_entity_questions_resolved_to_another_part_or_record": _ratio(missing_wrong, missing_n),
    }
    total = len(rows)
    read = sum(v for (g, p), v in intents.items() if p is not None)
    agree = sum(v for (g, p), v in intents.items() if p == g)
    out["understanding"] = {
        "note": "QuestionSpec readings mapped to taxonomy intents for measurement; 'unread' means no route reads "
                "the question and it goes to the model-assisted path",
        "read": _ratio(read, total),
        "agree_when_read": _ratio(agree, read),
        "by_intent": by_intent,
    }
    return out


def _id_in_text(entity_id: str, text: str) -> bool:
    return entity_id.casefold() in text.casefold()


def _ratio(n: int, d: int) -> dict[str, Any]:
    return {"n": n, "of": d, "rate": round(n / d, 3) if d else None}


# --- retrieval metrics ---------------------------------------------------------------------

DOC_INTENTS = ("INT-01", "INT-02", "INT-03", "INT-06", "INT-08")


def retrieval(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Document-level ranking on dev questions whose annotations grade a document >= 2."""
    from medgraph.agent.router import _context_system, _query_text
    from medgraph.understanding.knowledge import knowledge_index
    from medgraph.understanding.retrieval import scope_documents, section_index
    from medgraph.understanding.spec import understand

    index = section_index()
    knowledge = knowledge_index()
    results: dict[str, dict[str, Any]] = {}
    for setting in ("unscoped", "system_scoped"):
        eligible = recall = Counter()
        recall = Counter()
        rr: list[float] = []
        hard_neg_above = version_fail = 0
        n = 0
        for r in rows:
            if r["intent_id"] not in DOC_INTENTS or r["answerability"] not in (
                    "answerable", "partially_answerable", "superseded_only"):
                continue
            relevant = {k.split(":", 1)[1].split("#")[0] for k, g in r["relevance"].items()
                        if k.startswith("doc:") and g >= 2}
            if not relevant:
                continue
            n += 1
            spec = understand(r["text"], knowledge)
            system = _context_system(spec, knowledge) if setting == "system_scoped" else None
            superseded = r["intent_id"] in ("INT-06", "INT-08")
            docs = scope_documents(knowledge, system, None, include_superseded=superseded)
            ranked = list(dict.fromkeys(h.passage.doc for h in index.search(_query_text(spec), docs=docs)))
            first = next((i for i, d in enumerate(ranked) if d in relevant), None)
            for k in KS:
                recall[k] += first is not None and first < k
            rr.append(0.0 if first is None else 1 / (first + 1))
            negatives = {h["ref"].split(":", 1)[1].split("#")[0] for h in r.get("hard_negatives", [])
                         if h["ref"].startswith("doc:")}
            cut = first if first is not None else len(ranked)
            hard_neg_above += bool(negatives & set(ranked[:cut]))
            if not superseded and first is not None:
                pass
            current_relevant = {d for d in relevant if knowledge.documents.get(d) and knowledge.documents[d].current}
            older = {x.id for d in current_relevant for x in knowledge.lineage(d) if not x.current}
            if current_relevant and older & set(ranked[:cut]):
                version_fail += 1
        results[setting] = {
            "questions": n,
            **{f"recall@{k}": _ratio(recall[k], n) for k in KS},
            "mrr": round(statistics.mean(rr), 3) if rr else None,
            "hard_negative_ranked_above_first_relevant": _ratio(hard_neg_above, n),
            "older_revision_ranked_above_first_relevant": _ratio(version_fail, n),
        }
    results["definition"] = ("dev questions with intent INT-01/02/03/06/08, answerable or partially answerable or "
                             "superseded_only, whose relevance grades name a document at grade >= 2; ranking by "
                             "the best section of each document; query = question without system and site names "
                             "(as the router builds it); current revisions only except INT-06/08")
    return results


# --- routed run over the whole dev split --------------------------------------------------------


class AbstainingModel:
    """Stands in for the model: always abstains. Only deterministic routes can answer."""

    def __init__(self) -> None:
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls += 1
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content="I don't know.", tool_calls=None))])


def routed(rows: list[dict[str, Any]]) -> dict[str, Any]:
    from medgraph.agent.agent import LLMConfig, answer
    from medgraph.evaluation import live_run

    stub = AbstainingModel()
    config = LLMConfig("http://stub", "stub", "stub")
    records = live_run.run(rows, ask=lambda q: answer(q, client=stub, config=config), quiet=True)
    routed_records = [r for r in records if (r.get("route") or {}).get("kind") == "deterministic"]
    by_route = defaultdict(lambda: Counter())
    for r in routed_records:
        by_route[r["route"]["name"]]["n"] += 1
        by_route[r["route"]["name"]]["behavior_match"] += r["behavior_match"]
    by_class = defaultdict(lambda: Counter())
    for r in records:
        c = by_class[r["answerability"]]
        c["n"] += 1
        c["routed"] += (r.get("route") or {}).get("kind") == "deterministic"
        c["routed_match"] += (r.get("route") or {}).get("kind") == "deterministic" and r["behavior_match"]
    mismatches = [{k: r[k] for k in ("question_id", "question", "expected_behavior", "response_status")}
                  | {"route": r["route"]["name"], "answer": r["answer"][:300]}
                  for r in routed_records if not r["behavior_match"]]
    return {
        "note": "All dev questions through the pipeline with a model that always abstains: only deterministic "
                "routes answer. Model-assisted questions are counted, not evaluated, here.",
        "questions": len(records),
        "routed": len(routed_records),
        "routed_behavior_match": sum(r["behavior_match"] for r in routed_records),
        "routed_answer_key": {"claims": sum(r["answer_key_claims"] for r in routed_records),
                              "covered": sum(r["answer_key_covered"] for r in routed_records)},
        "routed_claim_status": dict(Counter(s for r in routed_records for s in r["claim_statuses"])),
        "routed_relevance": dict(Counter(r["relevance"] for r in routed_records)),
        "routed_unsupported_in_answer": sum(r["unsupported_in_answer"] for r in routed_records),
        "by_route": {k: dict(v) for k, v in sorted(by_route.items())},
        "by_answerability": {k: dict(v) for k, v in sorted(by_class.items())},
        "routed_mismatches": mismatches,
        "median_routed_total_ms": round(statistics.median(r["execution"]["total_ms"] for r in routed_records), 1)
        if routed_records else None,
        "median_routed_source_queries": statistics.median(r["execution"]["source_queries"] for r in routed_records)
        if routed_records else None,
    }


# --- retrospective relevance of the Mission 04 live runs --------------------------------------


def retrospective(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The Mission 05A rubric on the saved Mission 04 runs (answer text and statuses only).

    Mission 04 records keep the answer, the response status and the claim
    statuses, not the claims. So the rubric is applied at answer level: an
    answer is relevant when its status is an acceptable behaviour for the
    question and every ID it names is the question's own (annotated
    components, systems, documents and records with relevance >= 1, or IDs
    written in the question); it is off-question when it names any other ID;
    an abstention (insufficient_evidence, verification_failed) is
    'no_answer'.
    """
    by_id = {r["question_id"]: r for r in rows}
    out = {}
    for name in ("offline", "snowflake"):
        path = REPO / "docs" / "evaluation" / "verification" / f"live_dev_run_{name}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        out[name] = answer_level_relevance(data["records"], by_id)
    out["rubric"] = retrospective.__doc__.split("\n\n", 1)[1].strip()
    return out


def answer_level_relevance(records: list[dict[str, Any]], by_id: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The retrospective rubric on any saved run, so Mission 04 and 05A are judged the same way."""
    from medgraph.evaluation.live_run import ACCEPTABLE

    verdicts: Counter = Counter()
    detail = []
    for rec in records:
        row = by_id[rec["question_id"]]
        status = rec.get("response_status")
        own = set(row["component_ids"]) | set(row["system_ids"]) | set(ID_RE.findall(row["text"]))
        own |= {k.split(":", 1)[1].split("#")[0].split("|")[0] for k, g in row["relevance"].items() if g >= 1}
        named = set(ID_RE.findall(rec.get("answer") or ""))
        if status in (None, "insufficient_evidence", "verification_failed"):
            verdict = "no_answer"
        elif named - own:
            verdict = "off_question"
        elif status in ACCEPTABLE[rec["expected_behavior"]]:
            verdict = "relevant"
        else:
            verdict = "wrong_behaviour"
        verdicts[verdict] += 1
        detail.append({"question_id": rec["question_id"], "status": status, "verdict": verdict,
                       "ids_not_the_questions_own": sorted(named - own)})
    return {"questions": len(records), "verdicts": dict(verdicts), "records": detail}


ANSWERING = ("answer_with_citations", "answer_and_correct_premise", "answer_partial_and_state_gap")


def run_metrics(data: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The before/after metrics of one saved live dev run. None where the run did not record it."""
    recs = data["records"]
    s = data["summary"]
    rel = answer_level_relevance(recs, by_id)["verdicts"]
    executions = [r.get("execution") for r in recs]
    measured = all(e is not None for e in executions)
    return {
        "behaviour_match": f"{s['behavior_match']}/{s['questions']}",
        "answer_key_claims_delivered": f"{s['answer_key_covered']}/{s['answer_key_claims']}",
        "unsupported_claims_in_final_answers": s.get("unsupported_in_answer"),
        "relevant_answers_rubric": f"{rel.get('relevant', 0)}/{len(recs)}",
        "off_question_answers_rubric": rel.get("off_question", 0),
        "incorrect_abstentions": sum(1 for r in recs if r["expected_behavior"] in ANSWERING
                                     and r.get("response_status") in (None, "insufficient_evidence",
                                                                      "verification_failed")),
        "errors_or_timeouts": s.get("errors", 0),
        "deterministic_routes": sum(1 for r in recs if (r.get("route") or {}).get("kind") == "deterministic")
        if measured else None,
        "model_calls": sum(e["model_calls"] for e in executions) if measured else None,
        "model_steps_recorded": sum(r.get("steps") or 0 for r in recs),
        "tool_calls": s.get("tool_calls"),
        "source_queries": sum(e["source_queries"] for e in executions) if measured else None,
        "median_seconds": s.get("median_seconds"),
        "max_seconds": s.get("max_seconds"),
    }


def before_after(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mission 04 runs against every saved Mission 05A dev run (repeats included, failures included)."""
    by_id = {r["question_id"]: r for r in rows}
    out: dict[str, Any] = {"mission_04": {}, "mission_05a": {}}
    for path in sorted((REPO / "docs" / "evaluation" / "verification").glob("live_dev_run_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if len(data.get("records", [])) == 26:
            out["mission_04"][path.stem] = run_metrics(data, by_id)
    for path in sorted(OUT_DIR.glob("live_dev_run_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        out["mission_05a"][path.stem] = {**run_metrics(data, by_id), "config": data.get("config")}
    return out


# --- citation policies on the saved model-path runs ---------------------------------------------

CLAIM_FIELDS = ("claim_id", "claim_type", "subject", "predicate", "object", "direction", "scope", "evidence_refs")


def _replay_ledger(record: dict[str, Any], view):
    """Rebuild a request's evidence ledger by re-running its recorded tool calls in order.

    Returns None when the evidence IDs differ from the recording (then the claims cannot be re-checked).
    """
    from medgraph.agent.runner import ToolRunner
    from medgraph.agent.tools import ToolArgumentError
    from medgraph.verification.ledger import EvidenceLedger

    ledger = EvidenceLedger(view.identity)
    runner = ToolRunner(ledger, [], prefix="call")
    for step in record["trace"]:
        try:
            _, ids = runner.call(step["tool"], step["args"], origin=step.get("origin") or "model")
        except ToolArgumentError:
            ids = []
        if ids != step["evidence_ids"]:
            return None
    return ledger


def citation_policies(paths: list) -> dict[str, Any]:
    """Strict against repair on the recorded model-path claims of saved runs (no model call).

    Basis is not in the saved records, so claims are re-checked with basis "any"; the strict
    replay is compared with the recorded status to show the replay is faithful.
    """
    from medgraph.verification.contracts import Claim
    from medgraph.verification.trusted import dataset_view
    from medgraph.verification.verifier import verify_claim

    view = dataset_view()
    totals: Counter = Counter()
    changed = []
    for path in paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        for rec in data["records"]:
            if (rec.get("route") or {}).get("kind") != "model" or not rec.get("claims"):
                continue
            totals["requests"] += 1
            ledger = _replay_ledger(rec, view)
            if ledger is None:
                totals["requests_not_replayable"] += 1
                continue
            for c in rec["claims"]:
                claim = Claim(**{k: c[k] for k in CLAIM_FIELDS if c.get(k) is not None},
                              dataset_identity=view.identity.get("fingerprint"))
                strict = verify_claim(claim, ledger, view, "strict")
                repair = verify_claim(claim, ledger, view, "repair")
                totals["claims"] += 1
                totals[f"strict_{strict.status}"] += 1
                totals[f"repair_{repair.status}"] += 1
                totals["strict_replay_equals_recorded"] += strict.status == c["status"]
                if strict.status != repair.status:
                    changed.append({"run": path.name, "question_id": rec["question_id"],
                                    "question": rec["question"], "claim": {k: c.get(k) for k in CLAIM_FIELDS},
                                    "strict": strict.status, "repair": repair.status,
                                    "citation_repair": repair.citation_repair})
    return {"runs": [p.name for p in paths], "totals": dict(sorted(totals.items())), "changed_by_repair": changed,
            "note": "Each changed claim is judged by hand in REPORT.md for whether it is about the question."}


def main() -> None:
    rows = load_dev()
    if "--citations" in sys.argv:
        paths = sorted(OUT_DIR.glob("live_*_model_only_run*.json")) + sorted(OUT_DIR.glob("live_regression_run_*_run*.json"))
        result = citation_policies(paths)
        print(json.dumps(result["totals"], indent=1))
        if "--write" in sys.argv:
            (OUT_DIR / "citation_policies.json").write_text(json.dumps(result, indent=1, default=str) + "\n",
                                                            encoding="utf-8")
        return
    if "--compare" in sys.argv:
        table = before_after(rows)
        print(json.dumps(table, indent=1, default=str))
        if "--write" in sys.argv:
            (OUT_DIR / "before_after.json").write_text(json.dumps(table, indent=1, default=str) + "\n",
                                                       encoding="utf-8")
        return
    report = {
        "component": component(rows),
        "retrieval": retrieval(rows),
        "routed": routed(rows),
        "retrospective_m04_relevance": retrospective(rows),
    }
    summary = {k: v for k, v in report.items()}
    print(json.dumps({"entity_resolution": {k: v for k, v in report["component"]["entity_resolution"].items()
                                            if k != "wrong_entity_examples"},
                      "understanding": {k: report["component"]["understanding"][k] for k in ("read", "agree_when_read")},
                      "retrieval": report["retrieval"],
                      "routed": {k: v for k, v in report["routed"].items() if k != "routed_mismatches"},
                      "retrospective": {k: v["verdicts"] for k, v in report["retrospective_m04_relevance"].items()
                                        if isinstance(v, dict)}}, indent=1, default=str))
    del summary
    if "--write" in sys.argv:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUT_DIR / "component_results.json").write_text(json.dumps(report, indent=1, default=str) + "\n",
                                                        encoding="utf-8")


if __name__ == "__main__":
    main()
