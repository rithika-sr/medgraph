# ADR 0002: Enforce agent grounding in code, through typed read-only tools

- Status: Accepted. Point 3 superseded by ADR 0007 (Mission 04).
- Recorded: 2026-12-23, after the fact.

## Context

The agent runs on a small local model (`qwen2.5:7b` through Ollama). Prompts
alone do not stop such a model from naming entities it was never shown, and
from confusing relationship directions (for example answering a "depends on"
question with "has part" facts). The agent must not invent records, and it
must not be able to change data.

## Decision

1. **Read-only, typed tools.** The agent can call five tools
   (`backend/src/medgraph/agent/tools.py`). Each wraps an existing read
   function and validates its arguments with a pydantic model that rejects
   unknown fields. There is no tool that writes, and none that accepts SQL.
2. **Relationship questions by name and direction.** `get_relationship` takes
   a predicate from an enum and a direction. A test keeps the enum equal to the
   ontology's object properties.
3. **A grounding check after the model answers.** `agent.py` extracts every
   entity ID from the final answer and requires each one to appear in the JSON
   of the tool results from the same run. If any does not, the answer is
   replaced with "I don't know." and `grounded` is set to `false`.
4. **Bounded runs.** At most 6 model steps, one retry for invalid tool
   arguments, a 60 second limit in the API, and tool errors reported in the
   trace rather than filled in.

## Consequences

- An answer that cites an entity no tool returned never reaches the user.
  Tests in `backend/tests/test_agent.py` cover this with a scripted model.
- The full trace is returned, so the web app can show every call and result.
- The check covers IDs only. A wrong statement about an entity that a tool did
  return passes. Names without IDs are not checked.
- Some correct answers are withheld, for example when the model mentions an ID
  from the question that no tool looked up. The design prefers a refusal.

## Alternatives considered

- **Prompt-only grounding.** Rejected: the model is the component being
  guarded, so it cannot also be the guard.
- **A second model as a judge.** Adds latency and cost, and is itself not
  deterministic.
- **Free-form SQL or SPARQL tools.** More flexible, but they widen what the
  model can do and make results harder to check.
