"""Tool-using agent over the MedGraph tools, with claim-level verification.

Provider-agnostic: a plain OpenAI-SDK client pointed at LLM_BASE_URL (local
Ollama by default). The model never answers the user directly:

- every tool call is validated by the typed registry before it runs;
- every successful tool result is split into evidence items (E1, E2, ...) in a
  request-scoped ledger (medgraph.verification.ledger);
- the model's final message is an answer plan: typed claims citing evidence;
- each claim is checked by deterministic rules against the ledger and the
  verified dataset (medgraph.verification.verifier);
- the answer is rendered from supported claims only, by fixed templates.

The Mission 00 ID check (``_grounding``) is kept: it still withholds prose that
names IDs no tool returned, and it fills the legacy ``grounded`` field. It is
not a correctness check (ADR 0007).

    uv run python -m medgraph.agent.agent "Is FSE-001 a Person?"
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from dataclasses import dataclass
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

from medgraph.agent.runner import ToolRunner
from medgraph.agent.tools import ToolArgumentError, openai_tool_schemas, TOOLS
from medgraph.snowflake_client import ENV_FILE
from medgraph.verification.ledger import EvidenceLedger
from medgraph.verification.plan import parse_plan
from medgraph.verification.render import respond
from medgraph.verification.trusted import TrustedView, dataset_view

MAX_STEPS = 6
ENTITY_ID_RE = re.compile(r"\b[A-Z]{2,5}-\d{3,4}\b")

SYSTEM_PROMPT = """You are the MedGraph assistant for a synthetic medical-device field-service dataset.
Rules:
1. Use ONLY facts returned by the tools in this conversation. Never use outside knowledge.
2. Never invent entities, IDs, names, relationships, numbers or evidence IDs.
3. Your final message is NOT prose: it is one JSON object, the answer plan (format at the end).
ID prefixes: DEPT=Department, SITE=HospitalSite, FSE=FieldServiceEngineer, SYS=ProductSystem,
PART=Part, PROC=ServiceProcedure, KA=KnowledgeArticle, INC=Incident, WO=WorkOrder.
For a question about ONE relationship (depends on, parts of, replaces, assigned to, ...) call
get_relationship with the matching predicate and direction. Use reason_about for class membership or an overview.
Relationships (a fact reads "subject predicate object"):
- med:hasPart / med:partOf = physical composition: a ProductSystem hasPart a Part; that Part is partOf it.
- med:dependsOn = one Part requires another Part to function (Part to Part, transitive).
  "X med:dependsOn Y" means X needs Y. X's dependencies are ONLY the "outgoing" med:dependsOn facts
  of X; "incoming" ones are parts that depend on X.
- These are DIFFERENT. Never treat the parts of X as what X depends on, or the reverse.
  Never infer a relationship yourself (e.g. "it is a part, so it is required"): only facts count.
- med:supersedes = a newer KnowledgeArticle replaces an older one (transitive).
- Inverse pairs: installedAt/hostsSystem (system and site), affects/affectedBy (incident and
  equipment), addresses/addressedBy (work order and incident), assignedTo/hasAssignee (work order
  and engineer), employs/employedBy (department and engineer). med:documents = article covers equipment.
- med:appliesTo = a ServiceProcedure applies to (is performed on) equipment.
Facts come split into outgoing and incoming. Answer only the relationship the user asked about.
If the tool says the entity has NO facts for that predicate (or none in the direction asked), say the
data has no such relationship for that entity and stop: do not substitute another relationship.
Directions: for a directional question pass the matching direction and report that direction:
"what does X depend on" = outgoing, "what depends on X" = incoming, "parts of X" = med:hasPart outgoing.
For an open question ("what is X related to", "how is X connected") use direction "both".
For a symptom, cause or how-to question: search_entities with the part or symptom words, then get_entity on the
KnowledgeArticle or ServiceProcedure found, and quote its sections (Symptom, Likely cause, Checks, Resolution).
Prefer the current article: one that no other article supersedes.
If several entities fit a vague question equally, reply with status "clarify" and their IDs as options.
Use status "out_of_scope" ONLY for questions about patients, clinical treatment, drug doses, prices or staffing.
Questions about equipment faults, symptoms, causes, parts, articles, procedures, incidents or work orders are in
scope: look them up first. If a lookup returns found=false, reply with status "not_found" and that ID as "subject".

ANSWER PLAN. Each tool result has an "evidence" map of IDs (E1, E2, ...). When you have the facts,
reply with ONLY this JSON object, no other text:
{"status": "answer", "claims": [ ... ]}
status: "answer" (give claims), "not_found" (the entity does not exist; add "subject": its ID),
"no_information" (the tools returned nothing that answers it; "claims": []),
"clarify" (several entities fit the question; add "options": their IDs), "out_of_scope".
Claim shapes (every claim lists the evidence IDs it relies on):
{"type": "relationship", "subject": ID, "predicate": "med:dependsOn", "object": ID, "basis": "stated" or "inferred", "evidence": ["E2"]}
{"type": "classification", "subject": ID, "object": "med:Person", "basis": "stated" or "inferred", "evidence": [...]}
{"type": "attribute", "subject": ID, "field": "criticality", "value": "medium", "evidence": [...]}
{"type": "collection", "subject": ID, "predicate": "med:hasPart", "direction": "outgoing" or "incoming", "items": [IDs], "scope": "complete" or "subset", "evidence": [...]}
{"type": "count", "subject": ID, "predicate": "med:dependsOn", "direction": "outgoing", "value": 2, "scope": "exact", "evidence": [...]}
{"type": "no_relationship", "subject": ID, "predicate": "med:dependsOn", "direction": "outgoing", "evidence": [...]}
{"type": "quotation", "subject": "KA-008", "section": "Resolution", "text": "words copied exactly from that section", "evidence": [...]}
{"type": "nonexistence", "subject": ID, "evidence": [...]}
basis: "stated" for source asserted, "inferred" for source inferred. Copy document text exactly; never paraphrase.
Subjects and objects are entity IDs from the tool results."""

DONT_KNOW = "I don't know."
REPAIR_PROMPT = ("Reply again with ONLY the JSON answer plan described in the system prompt: "
                 "no prose, claims citing evidence IDs.")


@dataclass(frozen=True)
class LLMConfig:
    """Where and how to reach the OpenAI-compatible chat endpoint."""

    base_url: str
    model: str
    api_key: str

    @classmethod
    def from_env(cls) -> "LLMConfig":
        """Read LLM_BASE_URL, LLM_MODEL and LLM_API_KEY (defaults: local Ollama).

        An empty key becomes a placeholder, since the SDK requires a non-empty one.
        """
        load_dotenv(ENV_FILE, override=False)
        return cls(
            base_url=os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1"),
            model=os.environ.get("LLM_MODEL", "qwen2.5:7b"),
            api_key=os.environ.get("LLM_API_KEY", "") or "unused",
        )


def make_client(config: LLMConfig) -> OpenAI:
    """Build an OpenAI SDK client for the configured endpoint (120 s request timeout)."""
    return OpenAI(base_url=config.base_url, api_key=config.api_key, timeout=120)


@dataclass
class _Call:
    id: str
    name: str
    arguments: str


def _tool_calls(message) -> list[_Call]:
    """Native tool calls, or a single tool call the model wrote as JSON text."""
    if message.tool_calls:
        return [_Call(c.id, c.function.name, c.function.arguments or "") for c in message.tool_calls]
    text = (message.content or "").strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    if text.startswith("{") and '"name"' in text:
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return []
        if isinstance(data, dict) and data.get("name") in TOOLS:
            args = data.get("arguments", {})
            return [_Call("text-call", data["name"], args if isinstance(args, str) else json.dumps(args))]
    return []


def _grounding(answer: str, trace: list[dict]) -> list[str]:
    """Entity IDs in the answer that no tool result contains."""
    evidence = json.dumps([t["result"] for t in trace if "result" in t], default=str)
    return sorted({i for i in ENTITY_ID_RE.findall(answer) if i not in evidence})


DEADLINE_S = 55.0  # inside the API's 60 s limit, leaving time to verify and render
MIN_MODEL_CALL_S = 3.0  # do not start a model call with less time than this left


def _route_label(name: str, kind: str, reason: str) -> dict[str, str]:
    return {"name": name, "kind": kind, "reason": reason}


def answer(
    question: str,
    *,
    client: Any | None = None,
    config: LLMConfig | None = None,
    max_steps: int = MAX_STEPS,
    view: TrustedView | None = None,
    route: bool = True,
    deadline_s: float = DEADLINE_S,
    citation_policy: str = "strict",
) -> dict[str, Any]:
    """Answer ``question`` from verified claims only.

    Deterministic first (ADR 0008): the question is read into a QuestionSpec
    against the verified dataset; a question a route reads with confidence is
    answered by that route's tool calls and claims, without a model. Otherwise
    the model-assisted loop runs, with the same tools, ledger, verifier and
    renderer. ``route=False`` runs the model loop alone (the scripted tests of
    the loop use it); routing also needs the verified dataset, so it is off
    when a test passes its own ``view``. ``citation_policy`` is "strict" (the
    default and the API's setting) or "repair" (verifier.verify_claim).

    Returns the AgentResponse fields plus the internal ``model_draft`` (the
    model's last message, never shown as an answer), ``run`` counters and,
    when the legacy ID check withheld a prose draft, ``withheld_draft``.
    Never raises for model or tool misbehaviour: it degrades to a typed refusal.
    """
    from medgraph.api import repository

    started = time.perf_counter()
    counters: dict[str, int] = {}
    token = repository.QUERY_COUNTER.set(counters)
    try:
        own_view = view is None
        view = view or dataset_view()
        ledger = EvidenceLedger(view.identity)
        trace: list[dict[str, Any]] = []
        runner = ToolRunner(ledger, trace)
        timings: dict[str, float] = {}
        spec = None
        routed = None
        why_model = "routing off"
        if route and own_view:
            from medgraph.agent.router import route as route_question
            from medgraph.understanding.knowledge import knowledge_index
            from medgraph.understanding.spec import understand

            t0 = time.perf_counter()
            index = knowledge_index()
            spec = understand(question, index)
            timings["understanding_ms"] = _ms(t0)
            t0 = time.perf_counter()
            runner.prefix = "route"
            routed, why_model = route_question(spec, runner, ledger, view, index)
            runner.prefix = "call"
            timings["routing_ms"] = _ms(t0)
        if routed is not None:
            out = _finish(routed.plan, ledger, view, trace, spec=spec, steps=0, prefix=routed.prefix,
                          gaps=routed.gaps, route=_route_label(routed.name, "deterministic", routed.reason),
                          completeness=routed.completeness, timings=timings, citation_policy=citation_policy)
        else:
            out = _model_loop(question, spec, client=client, config=config, max_steps=max_steps, view=view,
                              ledger=ledger, trace=trace, runner=runner, timings=timings,
                              deadline=started + deadline_s, why=why_model, citation_policy=citation_policy)
        out["execution"] = {
            **{k: round(v, 2) for k, v in timings.items()},
            "total_ms": _ms(started),
            "model_calls": out["run"].get("model_calls", 0),
            "tool_calls": runner.stats["tool_calls"],
            "cached_tool_calls": runner.stats["cached_calls"],
            "tool_ms": round(runner.stats["tool_ms"], 2),
            "retrieval_ms": round(runner.stats["retrieval_ms"], 2),
            "source_queries": counters.get("source_queries", 0),
            "source_connections": counters.get("source_connections", 0),
            "candidate_claims": out["verification_summary"]["proposed"],
            "deadline_s": deadline_s,
            "deadline_reached": out["run"].get("deadline_reached", False),
        }
        return out
    finally:
        repository.QUERY_COUNTER.reset(token)


def _ms(since: float) -> float:
    return round((time.perf_counter() - since) * 1000, 2)


def _finish(plan, ledger: EvidenceLedger, view: TrustedView, trace: list[dict], *, spec, steps: int,
            route: dict[str, str], timings: dict[str, float], draft: str | None = None, failure: str | None = None,
            failure_status: str = "verification_failed", prefix: str = "", gaps: list[str] | None = None,
            completeness: dict | None = None, run: dict | None = None, citation_policy: str = "strict",
            **extra) -> dict[str, Any]:
    from medgraph.understanding import relevance

    t0 = time.perf_counter()
    judge = (lambda results: relevance.check(spec, results, view, ledger)) if spec is not None else None
    response = respond(plan, ledger, view, trace=trace, steps=steps, failure=failure,
                       failure_status=failure_status, prefix=prefix, gaps=gaps, relevance=judge,
                       citation_policy=citation_policy)
    response.route = route
    response.question = spec.public() if spec is not None else None
    response.relevance = relevance.check(spec, response.claims, view, ledger)
    response.completeness = completeness or _completeness(response)
    timings["verification_ms"] = _ms(t0)
    out = response.model_dump(mode="json")
    out["grounded"] = not _grounding(out["answer"], trace)
    # Internal, never sent to clients: the model's last message and run counters.
    out["model_draft"] = draft
    out["run"] = {"plan_parsed": plan is not None, "verification_ms": timings["verification_ms"],
                  "evidence_items": len(ledger), "tool_errors": len(ledger.errors), **(run or {})}
    out.update(extra)
    return out


def _completeness(response) -> dict[str, Any]:
    """Completeness when no route described it: from the response status only."""
    status = {"answered": "complete", "partially_answered": "partial", "not_found": "complete",
              "out_of_scope": "complete"}.get(response.response_status, "none")
    return {"status": status, "asked": [], "missing": [], "basis": "response status (model-assisted path)"}


def _resolved_note(spec) -> str:
    """The user's references that resolved to dataset entities, for the model. Only verified IDs."""
    if spec is None:
        return ""
    parts = [f"{r.text} = {r.entity_id}" for r in spec.references if r.status == "resolved" and r.entity_id
             and r.text.upper() != r.entity_id]
    return f"\n\n(Names in this question that match dataset entities: {'; '.join(parts)}.)" if parts else ""


def _model_loop(question: str, spec, *, client, config, max_steps: int, view: TrustedView,
                ledger: EvidenceLedger, trace: list[dict], runner: ToolRunner, timings: dict[str, float],
                deadline: float, why: str, citation_policy: str = "strict") -> dict[str, Any]:
    config = config or LLMConfig.from_env()
    client = client or make_client(config)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question + _resolved_note(spec)},
    ]
    retried_bad_args = False
    repaired = False
    model_calls = 0
    model_ms = 0.0
    label = _route_label("model_assisted", "model", why)

    def finish(plan, steps: int, **kw) -> dict[str, Any]:
        timings["model_ms"] = round(model_ms, 2)
        if spec is not None:
            spec.model_interpretation = [{"tool": t["tool"], "args": t["args"]} for t in trace
                                         if t.get("origin") == "model"]
        run = {"repair_used": repaired, "model_calls": model_calls, **kw.pop("run", {})}
        return _finish(plan, ledger, view, trace, spec=spec, steps=steps, route=label, timings=timings, run=run,
                       citation_policy=citation_policy, **kw)

    for step in range(1, max_steps + 1):
        remaining = deadline - time.perf_counter()
        if remaining < MIN_MODEL_CALL_S:
            return finish(None, step - 1, failure=f"(The time budget ran out after {step - 1} model steps.)",
                          failure_status="insufficient_evidence", run={"deadline_reached": True})
        t0 = time.perf_counter()
        model_calls += 1
        response = client.chat.completions.create(
            model=config.model,
            messages=messages,
            tools=openai_tool_schemas(),
            temperature=0,
            timeout=remaining,
        )
        model_ms += (time.perf_counter() - t0) * 1000
        message = response.choices[0].message
        calls = _tool_calls(message)

        if not calls:
            text = (message.content or "").strip()
            plan = parse_plan(text, view.fingerprint)
            if plan is not None:
                return finish(plan, step, draft=text)
            ungrounded = _grounding(text, trace)
            if ungrounded:
                out = finish(None, step, draft=text,
                             failure=f"(A draft answer cited {', '.join(ungrounded)}, which no tool "
                                     "returned, so it was withheld.)", withheld_draft=text)
                out["grounded"] = False
                return out
            if not ENTITY_ID_RE.search(text):
                # Prose naming no entity carries no checkable claim: treat it as an abstention.
                return finish(None, step, draft=text, failure_status="insufficient_evidence",
                              failure="The model gave no checkable answer.")
            if repaired or step == max_steps:
                return finish(None, step, draft=text,
                              failure="The model answered in prose, which cannot be checked, so it is not shown.")
            repaired = True  # one format repair, inside the same step budget
            messages.append({"role": "assistant", "content": text})
            messages.append({"role": "user", "content": REPAIR_PROMPT})
            continue

        messages.append({
            "role": "assistant",
            "content": message.content or "",
            "tool_calls": [
                {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}}
                for c in calls
            ],
        })
        for call in calls:
            try:
                content, _ids = runner.call(call.name, call.arguments, origin="model")
            except ToolArgumentError as exc:
                if retried_bad_args:
                    return finish(None, step, failure=f"(The tool request was invalid twice: {exc})",
                                  failure_status="insufficient_evidence")
                retried_bad_args = True
                content = {
                    "error": f"Invalid arguments, nothing was run. {exc}. Correct the arguments and try again."
                }
            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": json.dumps(content, default=str),
            })

    return finish(None, max_steps, failure=f"(Step limit of {max_steps} reached without a final answer.)",
                  failure_status="insufficient_evidence")


def _show(value: Any, limit: int = 500) -> str:
    text = json.dumps(value, default=str)
    return text if len(text) <= limit else text[:limit] + f"... (+{len(text) - limit} chars)"


def main(argv: list[str] | None = None) -> None:
    """CLI: answer one question and print the answer and the tool trace."""
    question = " ".join(argv if argv is not None else sys.argv[1:]).strip()
    if not question:
        raise SystemExit('usage: python -m medgraph.agent.agent "<question>"')
    result = answer(question)
    print(f"Q: {question}\n")
    print(f"A: {result['answer']}\n")
    summary = result["verification_summary"]
    print(f"status={result['response_status']} supported={summary['supported']}/{summary['proposed']} "
          f"steps={result['steps']} tool_calls={len(result['trace'])} (legacy grounded={result['grounded']})")
    for claim in result["claims"]:
        c = claim["claim"]
        print(f"  [{claim['status']}] {c['claim_type']} {c['subject']} {c.get('predicate') or ''} "
              f"{c.get('object') if c.get('object') is not None else ''}: {claim['reason']}")
    for i, entry in enumerate(result["trace"], 1):
        print(f"\n[{i}] {entry['tool']}({_show(entry['args'], 200)})")
        if "error" in entry:
            print(f"    error: {entry['error']}")
        else:
            print(f"    result: {_show(entry['result'])}")


if __name__ == "__main__":
    main()
