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

from medgraph.agent.tools import ToolArgumentError, get_tool, openai_tool_schemas, TOOLS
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


def answer(
    question: str,
    *,
    client: Any | None = None,
    config: LLMConfig | None = None,
    max_steps: int = MAX_STEPS,
    view: TrustedView | None = None,
) -> dict[str, Any]:
    """Answer ``question`` from verified claims only.

    Returns the AgentResponse fields (response_status, answer, claims,
    citations, verification_summary, limitations, dataset_identity, trace,
    steps, grounded) plus the internal ``model_draft`` (the model's last
    message, never shown as an answer) and, when the legacy ID check withheld
    a prose draft, ``withheld_draft``. Never raises for model or tool
    misbehaviour: it degrades to a typed refusal.
    """
    config = config or LLMConfig.from_env()
    client = client or make_client(config)
    view = view or dataset_view()
    ledger = EvidenceLedger(view.identity)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    trace: list[dict[str, Any]] = []
    retried_bad_args = False
    repaired = False

    def finish(plan, steps: int, draft: str | None = None, failure: str | None = None,
               failure_status: str = "verification_failed", **extra) -> dict[str, Any]:
        started = time.perf_counter()
        response = respond(plan, ledger, view, trace=trace, steps=steps, failure=failure,
                           failure_status=failure_status)
        out = response.model_dump(mode="json")
        out["grounded"] = not _grounding(out["answer"], trace)
        # Internal, never sent to clients: the model's last message and run counters.
        out["model_draft"] = draft
        out["run"] = {"repair_used": repaired, "plan_parsed": plan is not None,
                      "verification_ms": round((time.perf_counter() - started) * 1000, 2),
                      "evidence_items": len(ledger), "tool_errors": len(ledger.errors)}
        out.update(extra)
        return out

    for step in range(1, max_steps + 1):
        response = client.chat.completions.create(
            model=config.model,
            messages=messages,
            tools=openai_tool_schemas(),
            temperature=0,
        )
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
            call_id = f"call-{len(trace) + 1}"
            try:
                tool = get_tool(call.name)
                args = tool.parse(call.arguments)
            except ToolArgumentError as exc:
                trace.append({"tool": call.name, "args": call.arguments, "error": str(exc), "tool_call_id": call_id})
                ledger.register_error(call_id, call.name, str(exc))
                if retried_bad_args:
                    return finish(None, step, failure=f"(The tool request was invalid twice: {exc})",
                                  failure_status="insufficient_evidence")
                retried_bad_args = True
                content: dict[str, Any] = {
                    "error": f"Invalid arguments, nothing was run. {exc}. Correct the arguments and try again."
                }
            else:
                try:
                    result = tool.run(args)
                except Exception as exc:  # tool/infrastructure failure: report, never invent
                    content = {"error": f"Tool failed: {type(exc).__name__}: {exc}"}
                    trace.append({"tool": tool.name, "args": args.model_dump(), "error": content["error"],
                                  "tool_call_id": call_id})
                    ledger.register_error(call_id, tool.name, content["error"])
                else:
                    items = ledger.register(call_id, tool.name, args.model_dump(), result)
                    trace.append({"tool": tool.name, "args": args.model_dump(), "result": result,
                                  "tool_call_id": call_id, "evidence_ids": [e.evidence_id for e in items]})
                    content = {**result, "evidence": ledger.index(items)}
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
