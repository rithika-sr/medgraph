"""Grounded tool-using agent over the MedGraph tools.

Provider-agnostic: a plain OpenAI-SDK client pointed at LLM_BASE_URL (local
Ollama by default). The agent may only state facts returned by its tools:

- the system prompt says so;
- every tool call is validated by the typed registry before it runs;
- after the model answers, every entity ID in the answer must appear in a tool
  RESULT, otherwise the draft is withheld and "I don't know" is returned.

    uv run python -m medgraph.agent.agent "Is FSE-001 a Person?"
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

from medgraph.agent.tools import ToolArgumentError, get_tool, openai_tool_schemas, TOOLS
from medgraph.snowflake_client import ENV_FILE

MAX_STEPS = 6
ENTITY_ID_RE = re.compile(r"\b[A-Z]{2,5}-\d{3,4}\b")

SYSTEM_PROMPT = """You are the MedGraph assistant for a synthetic medical-device field-service dataset.
Rules:
1. Answer ONLY with facts returned by the tools in this conversation. Never use outside knowledge.
2. Never invent entities, IDs, names, relationships or numbers.
3. If the tools return found=false, no results, or an error, say you don't know or that it was not found.
4. Cite the entity IDs you relied on.
5. Be brief.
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
For an open question ("what is X related to", "how is X connected") use direction "both"."""

DONT_KNOW = "I don't know."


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
) -> dict[str, Any]:
    """Answer ``question`` using only tool results.

    Returns {"answer", "trace": [{tool, args, result|error}], "steps", "grounded"}.
    Never raises for model or tool misbehaviour: it degrades to "I don't know".
    """
    config = config or LLMConfig.from_env()
    client = client or make_client(config)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    trace: list[dict[str, Any]] = []
    retried_bad_args = False

    def done(text: str, steps: int, grounded: bool = True, **extra) -> dict[str, Any]:
        return {"answer": text, "trace": trace, "steps": steps, "grounded": grounded, **extra}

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
            text = (message.content or "").strip() or DONT_KNOW
            ungrounded = _grounding(text, trace)
            if ungrounded:
                return done(
                    f"{DONT_KNOW} (A draft answer cited {', '.join(ungrounded)}, which no tool "
                    "returned, so it was withheld.)",
                    step, grounded=False, withheld_draft=text,
                )
            return done(text, step)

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
                tool = get_tool(call.name)
                args = tool.parse(call.arguments)
            except ToolArgumentError as exc:
                trace.append({"tool": call.name, "args": call.arguments, "error": str(exc)})
                if retried_bad_args:
                    return done(f"{DONT_KNOW} (The tool request was invalid twice: {exc})", step)
                retried_bad_args = True
                content: dict[str, Any] = {
                    "error": f"Invalid arguments, nothing was run. {exc}. Correct the arguments and try again."
                }
            else:
                try:
                    content = tool.run(args)
                    trace.append({"tool": tool.name, "args": args.model_dump(), "result": content})
                except Exception as exc:  # tool/infrastructure failure: report, never invent
                    content = {"error": f"Tool failed: {type(exc).__name__}: {exc}"}
                    trace.append({"tool": tool.name, "args": args.model_dump(), "error": content["error"]})
            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": json.dumps(content, default=str),
            })

    return done(f"{DONT_KNOW} (Step limit of {max_steps} reached without a final answer.)", max_steps)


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
    print(f"grounded={result['grounded']} steps={result['steps']} tool_calls={len(result['trace'])}")
    for i, entry in enumerate(result["trace"], 1):
        print(f"\n[{i}] {entry['tool']}({_show(entry['args'], 200)})")
        if "error" in entry:
            print(f"    error: {entry['error']}")
        else:
            print(f"    result: {_show(entry['result'])}")


if __name__ == "__main__":
    main()
