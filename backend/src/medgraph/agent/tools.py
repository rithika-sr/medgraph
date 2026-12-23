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

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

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


# The argument models below deliberately have no docstrings: pydantic puts a
# class docstring into the JSON schema sent to the LLM, which would change the
# agent's prompt. Field descriptions are the model-facing text.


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


# Every owl:ObjectProperty in ontology/medgraph.ttl. An offline test asserts this
# equals the ontology's set exactly, so a new relationship forces an update here.
RELATIONSHIP_PREDICATES = (
    "med:addressedBy", "med:addresses", "med:affectedBy", "med:affects", "med:appliesTo",
    "med:assignedTo",
    "med:dependsOn", "med:documents", "med:employedBy", "med:employs", "med:hasAssignee",
    "med:hasPart", "med:hostsSystem", "med:installedAt", "med:partOf", "med:supersedes",
)


class RelationshipArgs(_Args):
    class_name: ClassName
    entity_id: EntityId
    predicate: Annotated[Literal[RELATIONSHIP_PREDICATES], Field(
        description="The ONE relationship asked about, e.g. med:dependsOn for 'depends on / "
                    "requires', med:hasPart for 'parts of / composed of'")]
    direction: Annotated[Literal["outgoing", "incoming", "both"], Field(
        description="outgoing: '<entity> predicate X' (e.g. what the entity depends on, its "
                    "parts); incoming: 'X predicate <entity>' (e.g. what depends on the "
                    "entity); both: an open question such as how the entity is connected")] = "both"


DocumentType = Literal["KnowledgeArticle", "ServiceProcedure"]


class KnowledgeSearchArgs(_Args):
    query: Annotated[str, Field(min_length=1, max_length=200,
                                description="Words describing the symptom, fault or task, e.g. 'tube overheating "
                                            "warning'")]
    entity_id: Annotated[str | None, Field(pattern=ENTITY_ID_PATTERN, max_length=32,
                                           description="Optional Part or ProductSystem ID: only documents about "
                                                       "it (for a system, about any of its parts)")] = None
    document_types: Annotated[list[DocumentType] | None, Field(max_length=2)] = None
    include_superseded: Annotated[bool, Field(description="Also search older revisions")] = False
    limit: Annotated[int, Field(ge=1, le=10)] = 5

    @field_validator("query")
    @classmethod
    def _has_words(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("the query is empty")
        return value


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
    entity = result["entity"]
    # Label every fact by its predicate AND its direction relative to the entity,
    # so the model picks the relationship it was asked about instead of guessing
    # from a flat, mixed list. No fact is dropped (beyond the usual list cap).
    groups: dict[str, dict[str, list]] = {}

    def add(triple: dict[str, str], item: dict[str, Any]) -> None:
        direction = "outgoing" if triple["s"] == entity else "incoming"
        groups.setdefault(triple["p"], {}).setdefault(direction, []).append(item)

    for t in result["asserted"]:
        add(t, {"fact": _triple(t), "source": "asserted"})
    for f in result["inferred"]:
        add(f["triple"], {"fact": _triple(f["triple"]), "source": "inferred", "rule": f["rule"],
                          "from": [_triple(t) for t in f["from"]]})

    facts: dict[str, dict[str, Any]] = {}
    for predicate in sorted(groups):
        facts[predicate] = {}
        for direction in ("outgoing", "incoming"):
            if direction in groups[predicate]:
                capped = _capped(groups[predicate][direction], direction)
                if "truncated" in capped:
                    capped[f"{direction}_truncated"] = capped.pop("truncated")
                facts[predicate].update(capped)
    missing = [p for p in RELATIONSHIP_PREDICATES if p not in facts]
    return {
        "found": True,
        "entity": entity,
        # Absent relationships first, stated plainly, so "none" is as visible as a fact.
        "no_facts_for": missing,
        "note": f"{entity} has NO facts at all for: {', '.join(missing) or 'none'}.",
        "how_to_read": "outgoing: facts '<entity> predicate X'; incoming: facts 'X predicate <entity>'",
        "facts_by_predicate": facts,
    }


def _get_relationship(args: RelationshipArgs) -> dict:
    """One relationship of one entity, both directions, from reason_about's data."""
    full = _reason_about(EntityArgs(class_name=args.class_name, entity_id=args.entity_id))
    if not full["found"]:
        return full
    entity = full["entity"]
    group = full["facts_by_predicate"].get(args.predicate, {})
    directions = ("outgoing", "incoming") if args.direction == "both" else (args.direction,)
    out: dict[str, Any] = {"found": True, "entity": entity, "predicate": args.predicate,
                           "direction": args.direction}
    shapes = {"outgoing": f"'{entity} {args.predicate} X'", "incoming": f"'X {args.predicate} {entity}'"}
    for direction in directions:
        if group.get(direction):
            out[direction] = group[direction]
            if f"{direction}_truncated" in group:
                out[f"{direction}_truncated"] = group[f"{direction}_truncated"]
        else:
            out[f"{direction}_note"] = f"{entity} has NO {direction} {args.predicate} facts ({shapes[direction]})."
    out["how_to_read"] = "; ".join(f"{d}: {shapes[d]}" for d in directions)
    return out


MAX_SECTIONS_PER_DOC = 3


def _search_knowledge(args: KnowledgeSearchArgs) -> dict:
    """Ranked article and procedure sections from the verified in-memory index (ADR 0008)."""
    from medgraph.api.readiness import STATE
    from medgraph.understanding.retrieval import INDEX_VERSION, scope_documents, section_index

    index = section_index()
    expected = STATE.check().expected or {}
    if index.identity.get("fingerprint") != expected.get("fingerprint"):
        raise ToolArgumentError("search_knowledge: the index belongs to another dataset than the verified source")
    knowledge = index.knowledge
    if args.entity_id is not None:
        cls = knowledge.classes.get(args.entity_id)
        if cls is None:
            prefix_class = {"PART": "Part", "SYS": "ProductSystem"}.get(args.entity_id.split("-")[0])
            return {"found": False, "class_name": prefix_class, "entity_id": args.entity_id}
        if cls not in ("Part", "ProductSystem"):
            raise ToolArgumentError(f"search_knowledge: entity_id must be a Part or ProductSystem, not a {cls}")
    docs = scope_documents(knowledge, args.entity_id, args.document_types, args.include_superseded)
    hits = index.search(args.query, docs=docs)
    by_doc: dict[str, list] = {}
    for h in hits:
        by_doc.setdefault(h.passage.doc, []).append(h)
    # Mission 05 (ADR 0009): BM25, then the graph mechanisms the dev experiment supported. Names in the query
    # text (read by the same resolver as the question) promote documents about the named part, a named document
    # brings its current revision, and an asked-for document class moves ahead. Order only; no new facts.
    from medgraph.retrieval.contracts import Query, Scope
    from medgraph.retrieval.graph import DEFAULT_TOOL_MECHANISMS, GraphRetriever
    from medgraph.retrieval.lexical import LexicalRetriever
    from medgraph.understanding.spec import understand

    graph = GraphRetriever(LexicalRetriever(index), **DEFAULT_TOOL_MECHANISMS)
    run = graph.retrieve(Query(args.query, understand(args.query, knowledge)),
                         Scope(args.entity_id, args.include_superseded), limit=200)
    allowed = docs | {r.document_id for r in run.results if any(p.kind == "document_lineage" for p in r.provenance)}
    first_result = {}
    for r in run.results:
        first_result.setdefault(r.document_id, r)
    ranked = [(d, by_doc.get(d, [])) for d in run.documents() if d in allowed and
              (args.document_types is None or knowledge.documents[d].class_name in args.document_types)]
    results = []
    for doc_id, doc_hits in ranked[: args.limit]:
        doc = knowledge.documents[doc_id]
        placed = first_result[doc_id]
        graph_reasons = [{"kind": p.kind, "detail": p.detail, "path": list(p.path)} for p in placed.provenance
                         if p.kind in ("entity_association", "document_lineage", "class_context")]
        sections = [{"section": h.passage.section, "text": h.passage.text, "score": h.score,
                     "matched_terms": h.matched, "fingerprint": h.passage.fingerprint}
                    for h in doc_hits[:MAX_SECTIONS_PER_DOC]]
        if not sections:  # reached through the graph, not by shared words: its first section, score 0
            label, text = doc.sections[0]
            sections = [{"section": label, "text": text, "score": 0.0, "matched_terms": [],
                         "fingerprint": next(p.fingerprint for p in index.passages
                                             if p.doc == doc_id and p.section == label)}]
        results.append({
            "doc": doc_id, "class": doc.class_name, "title": doc.title,
            "score": doc_hits[0].score if doc_hits else 0.0,
            "version": {"current": doc.current, "superseded_by": sorted(doc.superseded_by),
                        "supersedes": sorted(doc.supersedes), "published_on": doc.published_on},
            "about": [{"predicate": "med:documents" if doc.class_name == "KnowledgeArticle" else "med:appliesTo",
                       "id": a} for a in sorted(doc.about)],
            "sections": sections,
            "graph": graph_reasons,
        })
    return {
        "query": args.query,
        "scope": {"entity_id": args.entity_id, "document_types": args.document_types,
                  "include_superseded": args.include_superseded, "documents_in_scope": len(docs)},
        "results": results,
        "total_documents_matched": len(ranked),
        "truncated": max(0, len(ranked) - args.limit),
        "index": INDEX_VERSION,
        "ranking": {"method": graph.name, "evaluation": "docs/evaluation/retrieval/REPORT.md"},
        "dataset": {"version": index.identity.get("version"), "fingerprint": index.identity.get("fingerprint")},
        "note": "score ranks word overlap and graph reasons only order documents: they are not evidence that a "
                "section answers the question",
    }


def _list_entities(args: ListArgs) -> dict:
    return _capped(repository.list_entities(args.class_name, args.limit), "entities")


# --- Registry --------------------------------------------------------------------


@dataclass(frozen=True)
class Tool:
    """A named, typed, read-only tool: validates its arguments, then runs."""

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
        """Run with arguments that were already validated by parse()."""
        return self.func(args)

    def __call__(self, **kwargs) -> dict:
        """Validate keyword arguments and run: tools are plain callables too."""
        return self.run(self.parse(kwargs))

    def openai_schema(self) -> dict:
        """This tool as an OpenAI function-calling schema."""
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
    "ALL asserted and inferred knowledge-graph facts about one entity, grouped by predicate "
    "and split into outgoing/incoming, plus no_facts_for; each inferred fact has its rule and "
    "the asserted facts it came from. Use for class membership (rdf:type) or an overview. "
    "For one specific relationship use get_relationship. Returns found=false if missing.",
    EntityArgs, _reason_about,
)
get_relationship = Tool(
    "get_relationship",
    "Asserted and inferred facts for ONE relationship predicate of one entity, in the direction "
    "asked: outgoing ('<entity> predicate X') or incoming ('X predicate <entity>'), or a note "
    "that the entity has NO such facts. Pick the predicate and direction that match the "
    "question: 'what does X depend on' = med:dependsOn outgoing (transitive); 'what depends "
    "on X' = med:dependsOn incoming; 'parts of X' = med:hasPart outgoing; 'what replaces X' = "
    "med:supersedes incoming. Returns found=false if the entity is missing.",
    RelationshipArgs, _get_relationship,
)
list_entities = Tool(
    "list_entities",
    "List entities of one class (IDs and labels), ordered by ID.",
    ListArgs, _list_entities,
)

search_knowledge = Tool(
    "search_knowledge",
    "Find knowledge article and service procedure sections (Symptom, Likely cause, Checks, Resolution, "
    "Revision note, ...) that share words with the query, ranked by word overlap and then by the graph: "
    "documents about a part named in the query, a named document with its current revision, and the class "
    "asked for (article or procedure) come first. Use for a symptom, cause "
    "or how-to question. Optional entity_id limits it to documents about one part or system. Current "
    "revisions only unless include_superseded. Quote returned text exactly.",
    KnowledgeSearchArgs, _search_knowledge,
)

TOOLS: dict[str, Tool] = {
    t.name: t for t in (search_entities, get_entity, reason_about, get_relationship, list_entities,
                        search_knowledge)
}


def get_tool(name: str) -> Tool:
    """Look up a registered tool. Raises ToolArgumentError for an unknown name."""
    try:
        return TOOLS[name]
    except KeyError:
        raise ToolArgumentError(f"unknown tool '{name}'. Available: {', '.join(TOOLS)}") from None


def openai_tool_schemas() -> list[dict]:
    """The tool definitions the model sees, in OpenAI function-calling format."""
    return [tool.openai_schema() for tool in TOOLS.values()]
