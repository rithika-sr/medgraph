"""Typed, read-only tool registry for the MedGraph agent.

Every tool wraps an EXISTING function (the read-only repository, which connects
as MEDGRAPH_READER, or the local reasoner). No new data access and no SQL: the
model only ever chooses a tool name and arguments, and the arguments are
validated by a Pydantic model with extra='forbid' before anything runs.

Results are compact JSON-able dicts so several fit in the model's context.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Annotated, Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from medgraph.api import repository
from medgraph.api.app import ENTITY_ID_PATTERN, entity_reasoning

MAX_ITEMS = 40  # cap on list items in any one tool result

ClassName = Literal[tuple(repository.CLASSES)]  # the 9 ontology classes
EntityId = Annotated[str, Field(pattern=ENTITY_ID_PATTERN, max_length=32,
                                description="Entity ID such as SYS-005 or PART-0023")]


class ToolArgumentError(ValueError):
    """Unknown tool or arguments that fail validation. Nothing was executed."""


# --- Argument models (what the model may send) ---------------------------------


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchArgs(_Args):
    query: Annotated[str, Field(min_length=1, max_length=100,
                                description="Text to find in entity names or titles")]
    limit: Annotated[int, Field(ge=1, le=10)] = 10


class EntityArgs(_Args):
    class_name: ClassName
    entity_id: EntityId


class ListArgs(_Args):
    class_name: ClassName
    limit: Annotated[int, Field(ge=1, le=20)] = 20


# --- Helpers ---------------------------------------------------------------------


def _capped(items: list, key: str) -> dict[str, Any]:
    out: dict[str, Any] = {key: items[:MAX_ITEMS]}
    if len(items) > MAX_ITEMS:
        out["truncated"] = len(items) - MAX_ITEMS
    return out


def _triple(t: dict[str, str]) -> str:
    return f"{t['s']} {t['p']} {t['o']}"


# --- Tool implementations (existing functions only) -----------------------------


def _search_entities(args: SearchArgs) -> dict:
    return _capped(repository.search(args.query, args.limit), "matches")


def _get_entity(args: EntityArgs) -> dict:
    found = repository.get_entity(args.class_name, args.entity_id)
    if found is None:
        return {"found": False, "class_name": args.class_name, "entity_id": args.entity_id}
    rels = [
        f"{r['direction']} {r['predicate']} {r['class']} {r['id']}"
        for r in found["relationships"]
    ]
    return {"found": True, "entity": found["entity"], **_capped(rels, "relationships")}


def _reason_about(args: EntityArgs) -> dict:
    result = entity_reasoning(args.class_name, args.entity_id)
    if result is None:
        return {"found": False, "class_name": args.class_name, "entity_id": args.entity_id}
    asserted = [_triple(t) for t in result["asserted"]]
    inferred = [
        {"fact": _triple(f["triple"]), "rule": f["rule"], "from": [_triple(t) for t in f["from"]]}
        for f in result["inferred"]
    ]
    out: dict[str, Any] = {"found": True, "entity": result["entity"]}
    out.update(_capped(asserted, "asserted"))
    capped_inferred = _capped(inferred, "inferred")
    if "truncated" in capped_inferred:
        capped_inferred["inferred_truncated"] = capped_inferred.pop("truncated")
    out.update(capped_inferred)
    return out


def _list_entities(args: ListArgs) -> dict:
    return _capped(repository.list_entities(args.class_name, args.limit), "entities")


# --- Registry --------------------------------------------------------------------


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args_model: type[_Args]
    func: Callable[[Any], dict]

    def parse(self, raw: str | dict | None) -> _Args:
        """Validate raw model output (JSON string or dict). Raises ToolArgumentError."""
        if raw is None or raw == "":
            raw = {}
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ToolArgumentError(f"{self.name}: arguments are not valid JSON ({exc.msg})") from None
        if not isinstance(raw, dict):
            raise ToolArgumentError(f"{self.name}: arguments must be a JSON object")
        try:
            return self.args_model.model_validate(raw)
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in exc.errors()
            )
            raise ToolArgumentError(f"{self.name}: {problems}") from None

    def run(self, args: _Args) -> dict:
        return self.func(args)

    def __call__(self, **kwargs) -> dict:
        """Validate keyword arguments and run: tools are plain callables too."""
        return self.run(self.parse(kwargs))

    def openai_schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": _strip_titles(self.args_model.model_json_schema()),
            },
        }


def _strip_titles(schema: Any) -> Any:
    if isinstance(schema, dict):
        return {k: _strip_titles(v) for k, v in schema.items() if k != "title"}
    if isinstance(schema, list):
        return [_strip_titles(v) for v in schema]
    return schema


search_entities = Tool(
    "search_entities",
    "Find entities whose name or title contains the given text (case-insensitive). "
    "Use this when you do not know an entity's ID. Returns id, class and label.",
    SearchArgs, _search_entities,
)
get_entity = Tool(
    "get_entity",
    "Look up one entity by class and ID: its stored fields and its directly related "
    "entities (e.g. a system's site, parts, incidents and documenting articles). "
    "Returns found=false if it does not exist.",
    EntityArgs, _get_entity,
)
reason_about = Tool(
    "reason_about",
    "Asserted AND inferred knowledge-graph facts about one entity, each inferred fact "
    "with its rule and the asserted facts it came from. Use for class membership "
    "(e.g. is X a Person), inverse links (a system's parts via med:hasPart) and "
    "transitive med:dependsOn / med:supersedes chains. Returns found=false if missing.",
    EntityArgs, _reason_about,
)
list_entities = Tool(
    "list_entities",
    "List entities of one class (IDs and labels), ordered by ID.",
    ListArgs, _list_entities,
)

TOOLS: dict[str, Tool] = {t.name: t for t in (search_entities, get_entity, reason_about, list_entities)}


def get_tool(name: str) -> Tool:
    try:
        return TOOLS[name]
    except KeyError:
        raise ToolArgumentError(f"unknown tool '{name}'. Available: {', '.join(TOOLS)}") from None


def openai_tool_schemas() -> list[dict]:
    """The tool definitions the model sees, in OpenAI function-calling format."""
    return [tool.openai_schema() for tool in TOOLS.values()]
