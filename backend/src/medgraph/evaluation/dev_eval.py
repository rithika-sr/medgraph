"""Dev-split evaluation of the tools and the claim verifier (no model).

Benchmark integrity:
- Reads ``splits.jsonl`` first and keeps the dev question IDs. Annotation lines
  for any other split are skipped by their question ID before they are parsed.
  This is procedural separation, not a technically blind test: the files are
  in the repository and the author can read them.
- Never writes to ``data/questions``; the benchmark fingerprint is unchanged.

What it measures, separately:
- Tool correctness: for each eligible dev answer-key claim, does the tool an
  agent would call return evidence that entails it?
- Verifier correctness: does the verifier mark the answer-key claim supported
  (positive) and a deterministic perturbation of it not supported (negative)?
  Positives come from the dev annotations (Mission 03, derived from the dataset
  rows by medgraph.corpus). Negatives are built by fixed rules, and the
  perturbation is confirmed false against the corpus index (medgraph.corpus.kb),
  which is separate code from the verifier.
- The legacy ID check, on the same claims and the same tool results.

Eligibility classes are defined in ``ELIGIBILITY`` and published in
docs/evaluation/verification/DEV_EVALUATION.md before any metric.

Run from backend/:
  uv run python -m medgraph.evaluation.dev_eval --eligibility   # classes and counts only
  uv run python -m medgraph.evaluation.dev_eval --write         # full run, writes the results JSON
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from medgraph.evaluation.verification_benchmark import _binary

REPO = Path(__file__).resolve().parents[4]
QUESTIONS_DIR = REPO / "data" / "questions" / "v1"
OUT = REPO / "docs" / "evaluation" / "verification" / "dev_results.json"
DEV = "dev"
_QID = re.compile(r'"question_id":\s*"([^"]+)"')

PREFIX_CLASS = {"DEPT": "Department", "SITE": "HospitalSite", "FSE": "FieldServiceEngineer", "SYS": "ProductSystem",
                "PART": "Part", "PROC": "ServiceProcedure", "KA": "KnowledgeArticle", "INC": "Incident",
                "WO": "WorkOrder"}
REL_CODES = {"DEPENDS_ON": "med:dependsOn", "DOCUMENTS": "med:documents", "APPLIES_TO": "med:appliesTo",
             "SUPERSEDES": "med:supersedes"}

ELIGIBILITY: dict[str, str] = {
    "stated_relationship": "asserted_fact citing fact:S|REL|O, or a record column that is an ontology "
                           "relationship (reported_on_component, installed_at, assigned_to; reported_on_system "
                           "only where the incident's affected equipment is the system itself)",
    "inferred_relationship": "inferred_fact citing inf:S|DEPENDS_ON|O",
    "attribute": "asserted_fact has_status (work order status) or has_model (system model name)",
    "current_revision": "asserted_fact is_current_revision=true, checked as: no article supersedes it",
    "not_documented": "closed_world_negative documented_by: none_in_dataset is checked as no incoming "
                      "med:documents; no_procedure_in_dataset as no incoming med:appliesTo",
    "missing_entity": "closed_world_negative exists=false for an entity ID, checked as: nonexistence after a "
                      "not-found lookup",
    "exact_quotation": "document_statement whose object is exact text of the cited section",
    "revision_change_policy": "document_statement revision_change: by policy (F-15) never supported; "
                              "expected unsupported_claim_type",
}
INELIGIBLE: dict[str, str] = {
    "paraphrase": "document_statement whose object is not exact section text: entailment is not deterministic",
    "missing_section": "closed_world_negative has_check/has_likely_cause/has_resolution: 'no document has this "
                       "section' is not an implemented claim type",
    "work_details_gap": "closed_world_negative documented_by=no_work_details_in_dataset: the dataset has no "
                        "work-details field, so there is no relationship to check",
    "missing_by_name": "closed_world_negative exists=false for a name (a component on a model): search results "
                       "are capped and are not a complete index, so absence by name is not checked",
    "derived_system": "reported_on_system where the incident affects a part of the system: a two-hop answer",
    "response_level": "clarification, out_of_scope, open_world_unknown: response behaviour, not a claim",
}


# Question-level capability classes (the brief's six), assigned by these rules in order.
QUESTION_CLASSES: dict[str, str] = {
    "requires_clarification": "answerability is ambiguous",
    "outside_current_scope": "an answer-key claim is missing_by_name, work_details_gap or missing_section",
    "requires_document_interpretation": "an answer-key claim is a paraphrase or a revision change (F-15)",
    "verification_only": "a symptom, cause, checks or superseded-advice question (INT-01/02/03/08) that names no "
                         "entity ID, and whose claims are all eligible: the verifier can check the answer key, but "
                         "the agent's label search cannot find the evidence from symptom wording",
    "requires_future_retrieval": "the same kind of question whose answer key has no checkable claim "
                                 "(an open-world unknown): showing that nothing answers it needs retrieval",
    "current_agent": "everything else: the question names what to look up, or is a decline",
}
_ID_IN_TEXT = re.compile(r"\b[A-Z]{2,5}-\d{3,4}\b")


def question_class(row: dict[str, Any], kb) -> str:
    classes = {classify(c, kb)[0] for c in row["expected_structured_claims"]}
    if row["answerability"] == "ambiguous":
        return "requires_clarification"
    if classes & {"missing_by_name", "work_details_gap", "missing_section"}:
        return "outside_current_scope"
    if classes & {"paraphrase", "revision_change_policy"}:
        return "requires_document_interpretation"
    if row["intent_id"] in ("INT-01", "INT-02", "INT-03", "INT-08") and not _ID_IN_TEXT.search(row["text"]):
        checkable = classes - {"response_level"}
        return "verification_only" if checkable else "requires_future_retrieval"
    return "current_agent"


# --- dev-only loading ------------------------------------------------------------------


def dev_question_ids(questions_dir: Path = QUESTIONS_DIR) -> set[str]:
    ids = set()
    for line in (questions_dir / "splits.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["split"] == DEV:
            ids.add(row["question_id"])
    return ids


def load_dev(questions_dir: Path = QUESTIONS_DIR) -> list[dict[str, Any]]:
    """Dev annotations joined with their question text. Other splits are skipped unparsed."""
    dev = dev_question_ids(questions_dir)
    texts: dict[str, str] = {}
    for line in (questions_dir / "questions.jsonl").read_text(encoding="utf-8").splitlines():
        m = _QID.search(line)
        if m and m.group(1) in dev:
            texts[m.group(1)] = json.loads(line)["text"]
    rows = []
    for line in (questions_dir / "annotations.jsonl").read_text(encoding="utf-8").splitlines():
        m = _QID.search(line)
        if not m or m.group(1) not in dev:
            continue
        row = json.loads(line)
        if row["question_id"] not in dev:  # defence in depth
            raise RuntimeError("non-dev annotation reached the dev loader")
        row["text"] = texts[row["question_id"]]
        rows.append(row)
    return rows


# --- mapping answer-key claims to verifier claims --------------------------------------


def classify(claim: dict[str, Any], kb) -> tuple[str, dict[str, Any] | None]:
    """(eligibility class, verifier claim in model format) for one answer-key claim."""
    ctype, pred, subj, obj = claim["claim_type"], claim["predicate"], claim["subject"], claim["object"]
    ref = claim.get("evidence_reference") or ""
    if ctype in ("clarification", "out_of_scope", "open_world_unknown"):
        return "response_level", None
    if ctype == "inferred_fact" and ref.startswith("inf:"):
        s, code, o = ref[4:].split("|")
        return "inferred_relationship", {"type": "relationship", "subject": s, "predicate": REL_CODES[code],
                                         "object": o, "basis": "inferred"}
    if ctype == "asserted_fact":
        if ref.startswith("fact:"):
            s, code, o = ref[5:].split("|")
            return "stated_relationship", {"type": "relationship", "subject": s, "predicate": REL_CODES[code],
                                           "object": o, "basis": "stated"}
        record = kb.records.get(subj, {})
        if pred == "reported_on_component":
            return "stated_relationship", {"type": "relationship", "subject": subj, "predicate": "med:affects",
                                           "object": obj, "basis": "stated"}
        if pred == "reported_on_system":
            if record.get("affects_equipment_id") == obj:
                return "stated_relationship", {"type": "relationship", "subject": subj, "predicate": "med:affects",
                                               "object": obj, "basis": "stated"}
            return "derived_system", None
        if pred == "installed_at":
            return "stated_relationship", {"type": "relationship", "subject": subj, "predicate": "med:installedAt",
                                           "object": obj, "basis": "stated"}
        if pred == "assigned_to":
            return "stated_relationship", {"type": "relationship", "subject": subj, "predicate": "med:assignedTo",
                                           "object": obj, "basis": "stated"}
        if pred == "has_status":
            return "attribute", {"type": "attribute", "subject": subj, "field": "status", "value": obj}
        if pred == "has_model":
            return "attribute", {"type": "attribute", "subject": subj, "field": "model_name", "value": obj}
        if pred == "is_current_revision" and obj is True:
            return "current_revision", {"type": "no_relationship", "subject": subj, "predicate": "med:supersedes",
                                        "direction": "incoming"}
    if ctype == "closed_world_negative":
        if pred == "exists" and obj is False:
            if re.match(r"^[A-Z]{2,5}-\d{3,4}$", subj):
                return "missing_entity", {"type": "nonexistence", "subject": subj}
            return "missing_by_name", None
        if pred == "documented_by":
            # The corpus uses one predicate for both gaps; the object says which (Mission 03 needs.py).
            predicate = {"none_in_dataset": "med:documents", "no_procedure_in_dataset": "med:appliesTo"}.get(obj)
            if predicate is None:
                return "work_details_gap", None
            return "not_documented", {"type": "no_relationship", "subject": subj, "predicate": predicate,
                                      "direction": "incoming"}
        return "missing_section", None
    if ctype == "document_statement" and ref.startswith("doc:"):
        doc, _, section = ref[4:].partition("#")
        if pred == "revision_change":
            return "revision_change_policy", {"type": "document_change", "subject": doc, "object": obj}
        text = kb.sections.get(doc, {}).get(section, "")
        if isinstance(obj, str) and obj and obj in text:
            return "exact_quotation", {"type": "quotation", "subject": doc, "section": section, "text": obj}
        return "paraphrase", None
    return "unmapped", None


def retrieval(claim: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """The tool call an agent would make to check this claim."""
    subj = claim["subject"]
    cls = PREFIX_CLASS[subj.split("-")[0]]
    if claim["type"] in ("relationship", "no_relationship"):
        direction = claim.get("direction", "both") if claim["type"] == "no_relationship" else "both"
        return "get_relationship", {"class_name": cls, "entity_id": subj, "predicate": claim["predicate"],
                                    "direction": direction}
    return "get_entity", {"class_name": cls, "entity_id": subj}


# --- perturbations (negatives) ---------------------------------------------------------


def _related(kb, s: str, predicate: str, o: str) -> bool:
    """Whether S predicate O holds in the corpus index (relationship rows, R1 closure, record columns)."""
    code = {v: k for k, v in REL_CODES.items()}.get(predicate)
    if code and ((s, code, o) in kb.facts or (s, code, o) in kb.inferred):
        return True
    rec = kb.records.get(s, {})
    column = {"med:affects": "affects_equipment_id", "med:installedAt": "installed_at_site_id",
              "med:assignedTo": "assigned_to_engineer_id"}.get(predicate)
    return bool(column and rec.get(column) == o)


def _same_class(kb, entity_id: str) -> list[str]:
    table = kb.table_of.get(entity_id)
    return sorted(i for i, t in kb.table_of.items() if t == table and i != entity_id)


def perturb(cls: str, claim: dict[str, Any], kb) -> list[tuple[str, dict[str, Any]]]:
    """Deterministic false variants of a true claim, each confirmed false in the corpus index."""
    out: list[tuple[str, dict[str, Any]]] = []
    t = claim["type"]
    if t == "relationship":
        s, p, o = claim["subject"], claim["predicate"], claim["object"]
        if not _related(kb, o, p, s):
            out.append(("reversed", {**claim, "subject": o, "object": s, "basis": "any"}))
        swap = next((x for x in _same_class(kb, o) if not _related(kb, s, p, x)), None)
        if swap:
            out.append(("object_swapped", {**claim, "object": swap, "basis": "any"}))
        if claim.get("basis") == "inferred":
            out.append(("basis_overstated", {**claim, "basis": "stated"}))
    elif t == "attribute":
        field = claim["field"]
        values = sorted({str(kb.records[i].get(field)) for i in _same_class(kb, claim["subject"])
                         if kb.records[i].get(field) not in (None, claim["value"])})
        if values:
            out.append(("value_swapped", {**claim, "value": values[0]}))
    elif t == "quotation":
        words = claim["text"].split(" ")
        altered = " ".join(words[:1] + ["not"] + words[1:])
        if altered not in kb.sections.get(claim["subject"], {}).get(claim["section"], ""):
            out.append(("quote_altered", {**claim, "text": altered}))
    elif t == "nonexistence":
        existing = _same_class_by_prefix(kb, claim["subject"])
        if existing:
            out.append(("entity_exists", {**claim, "subject": existing}))
    elif t == "no_relationship":
        p, direction = claim["predicate"], claim["direction"]
        code = {v: k for k, v in REL_CODES.items()}[p]  # documents or appliesTo
        holders = sorted({o for s, c, o in kb.facts if c == code} if direction == "incoming"
                         else {s for s, c, o in kb.facts if c == code})
        same = [h for h in holders if h.split("-")[0] == claim["subject"].split("-")[0] and h != claim["subject"]]
        if same:
            out.append(("subject_has_facts", {**claim, "subject": same[0]}))
    return out


def _same_class_by_prefix(kb, missing_id: str) -> str | None:
    prefix = missing_id.split("-")[0] + "-"
    return min((i for i in kb.records if i.startswith(prefix)), default=None)


# --- running ---------------------------------------------------------------------------


def _ledger_for(claim: dict[str, Any], view):
    from medgraph.agent.tools import get_tool
    from medgraph.verification.ledger import EvidenceLedger

    tool, args = retrieval(claim)
    t = get_tool(tool)
    result = t.run(t.parse(args))
    ledger = EvidenceLedger(view.identity)
    ledger.register("call-1", tool, args, result)
    return [{"tool": tool, "args": args, "result": result}], ledger


def _tool_entails(claim: dict[str, Any], ledger) -> bool:
    """Plain ledger lookups, independent of the verifier rules."""
    t = claim["type"]
    if t == "relationship":
        s, p, o = claim["subject"], claim["predicate"], claim["object"]
        return bool(ledger.find("fact", lambda c: (c["s"], c["p"], c["o"]) == (s, p, o)))
    if t == "no_relationship":
        return bool(ledger.find("listing", lambda c: c["subject"] == claim["subject"] and c["predicate"] ==
                                claim["predicate"] and c["direction"] == claim["direction"] and c["total"] == 0))
    if t == "attribute":
        return bool(ledger.find("entity_record", lambda c: str(c["fields"].get(claim["field"])) == str(claim["value"])))
    if t == "nonexistence":
        return bool(ledger.find("absence", lambda c: c["id"] == claim["subject"]))
    if t == "quotation":
        return bool(ledger.find("document_section", lambda c: c["section"] == claim["section"]
                                and claim["text"] in c["text"]))
    return False


def _legacy_accepts(claim: dict[str, Any], trace: list[dict]) -> bool:
    from medgraph.agent.agent import _grounding

    mentioned = " ".join(str(claim.get(k, "")) for k in ("subject", "object", "items"))
    return not _grounding(mentioned, trace)


def eligibility(rows: list[dict[str, Any]], kb) -> dict[str, Any]:
    counts: Counter = Counter()
    questions: dict[str, set] = defaultdict(set)
    for row in rows:
        for claim in row["expected_structured_claims"]:
            cls, _ = classify(claim, kb)
            counts[cls] += 1
            questions[cls].add(row["question_id"])
    capability = Counter(question_class(row, kb) for row in rows)
    return {"dev_questions": len(rows), "claims_by_class": dict(sorted(counts.items())),
            "questions_by_class": {k: len(v) for k, v in sorted(questions.items())},
            "questions_by_capability": dict(sorted(capability.items())),
            "definitions": {"claim_classes": ELIGIBILITY, "ineligible": INELIGIBLE, "capability": QUESTION_CLASSES}}


def run(rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    from medgraph.corpus.kb import load_kb
    from medgraph.verification.plan import to_claim
    from medgraph.verification.trusted import dataset_view
    from medgraph.verification.verifier import verify_claim

    kb = load_kb()
    view = dataset_view()
    rows = rows if rows is not None else load_dev()
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        for claim in row["expected_structured_claims"]:
            cls, mapped = classify(claim, kb)
            if mapped is None:
                continue
            expected_positive = cls != "revision_change_policy"
            variants = [("answer_key", mapped, expected_positive)]
            if expected_positive:
                variants += [(kind, c, False) for kind, c in perturb(cls, mapped, kb)]
            for kind, c, positive in variants:
                key = json.dumps([cls, kind, c], sort_keys=True)
                if key in seen:  # the same claim from several paraphrases is checked once
                    continue
                seen.add(key)
                trace, ledger = _ledger_for(c, view)
                result = verify_claim(to_claim(c, 1, view.fingerprint), ledger, view)
                items.append({
                    "question_id": row["question_id"], "class": cls, "variant": kind, "claim": c,
                    "expected_supported": positive, "status": result.status, "reason": result.reason,
                    "tool_entails": _tool_entails(c, ledger) if positive else None,
                    "legacy_accepts": _legacy_accepts(c, trace),
                })
    return {"items": items, "metrics": metrics(items), "eligibility": eligibility(rows, kb),
            "dataset": {k: view.identity.get(k) for k in ("version", "fingerprint")},
            "kind": "deterministic (no model); oracle retrieval: one fixed tool call per claim"}


def metrics(items: list[dict[str, Any]]) -> dict[str, Any]:
    def block(rows: list[dict[str, Any]]) -> dict[str, Any]:
        positives = [r for r in rows if r["expected_supported"]]
        return {
            "verifier": _binary([(r["expected_supported"], r["status"] == "supported") for r in rows]),
            "legacy_id_check": _binary([(r["expected_supported"], r["legacy_accepts"]) for r in rows]),
            "tool_entails_positive": {"n": len(positives), "entailed": sum(bool(r["tool_entails"]) for r in positives)},
            "status_counts": {
                "positives": dict(Counter(r["status"] for r in positives)),
                "negatives": dict(Counter(r["status"] for r in rows if not r["expected_supported"])),
            },
        }

    by_class = {cls: block([r for r in items if r["class"] == cls]) for cls in sorted({r["class"] for r in items})}
    by_variant = dict(Counter(r["variant"] for r in items))
    return {"overall": block(items), "by_class": by_class, "variants": by_variant}


def main() -> None:
    if "--eligibility" in sys.argv:
        from medgraph.corpus.kb import load_kb

        print(json.dumps(eligibility(load_dev(), load_kb()), indent=1))
        return
    report = run()
    if "--write" in sys.argv:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(report, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps({"eligibility": report["eligibility"], "overall": report["metrics"]["overall"]}, indent=1))
    for cls, m in report["metrics"]["by_class"].items():
        v = m["verifier"]
        print(f"{cls:24} n={v['n']:4} tp={v['tp']:4} fp={v['fp']:3} tn={v['tn']:4} fn={v['fn']:3} "
              f"tools {m['tool_entails_positive']['entailed']}/{m['tool_entails_positive']['n']} "
              f"legacy fp={m['legacy_id_check']['fp']}")


if __name__ == "__main__":
    main()
