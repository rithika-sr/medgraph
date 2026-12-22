"""MedGraph read-only API.

    uv run uvicorn medgraph.api.app:app --port 8000

Entity and search endpoints read Snowflake (SELECT only, bound parameters).
The reasoning endpoint builds the RDF graph from the deterministic synthetic
dataset and runs the bounded reasoner locally. POST /agent wraps the existing
grounded agent (medgraph.agent.agent.answer), which needs a local LLM (Ollama).
"""

from __future__ import annotations

import asyncio
from functools import lru_cache
from typing import Annotated, Any

import openai
from fastapi import FastAPI, HTTPException, Path, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD
from rdflib.term import Node

from medgraph.api import repository
from medgraph.graph.build_graph import ID_BASE, MED, build_asserted_graph, instance_iri
from medgraph.graph.reasoner import Proof, load_ontology, reason
from medgraph.synthetic_data import generate_dataset

ENTITY_ID_PATTERN = r"^[A-Z]+-[0-9]+$"

app = FastAPI(
    title="MedGraph API",
    version="0.1.0",
    description="Read-only access to the synthetic MedGraph field-service data and reasoner.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

EntityId = Annotated[str, Path(pattern=ENTITY_ID_PATTERN, max_length=32)]


# --- Response models ------------------------------------------------------------


class Health(BaseModel):
    """Liveness response."""

    status: str


class AgentQuestion(BaseModel):
    """One natural-language question for the agent (1 to 500 characters)."""

    model_config = ConfigDict(extra="forbid")
    question: Annotated[str, Field(min_length=1, max_length=500)]


class AgentAnswer(BaseModel):
    """Same shape the agent CLI prints. The agent's internal withheld_draft (an
    ungrounded draft kept for debugging) is deliberately not exposed."""
    answer: str
    trace: list[dict[str, Any]]
    grounded: bool
    steps: int


# --- Helpers --------------------------------------------------------------------

PREFIXES = (
    ("med", str(MED)),
    ("rdf", str(RDF)),
    ("rdfs", str(RDFS)),
    ("owl", str(OWL)),
    ("xsd", str(XSD)),
    ("id", ID_BASE),
)


def curie(term: Node) -> str:
    """Compact form of an RDF term, e.g. med:Part or id:Part/PART-0001.

    Literals keep their datatype as a CURIE; unknown IRIs are shown as <iri>.
    """
    if isinstance(term, Literal):
        if term.datatype is None:
            return f'"{term}"'
        return f'"{term}"^^{curie(URIRef(term.datatype))}'
    text = str(term)
    for prefix, namespace in PREFIXES:
        if text.startswith(namespace):
            return f"{prefix}:{text[len(namespace):]}"
    return f"<{text}>"


def triple_json(triple: tuple[Node, Node, Node]) -> dict[str, str]:
    """A triple as {"s", "p", "o"} CURIE strings."""
    s, p, o = triple
    return {"s": curie(s), "p": curie(p), "o": curie(o)}


def require_class(class_name: str) -> repository.ClassInfo:
    """Mapping for an ontology class name; HTTP 400 for an unknown one."""
    try:
        return repository.class_info(class_name)
    except repository.UnknownClassError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@lru_cache(maxsize=1)
def knowledge_graph() -> tuple[Graph, Graph, list[Proof]]:
    """Asserted graph, inferred graph and proofs; built once (deterministic)."""
    asserted = build_asserted_graph(generate_dataset(seed=42))
    inferred, proofs = reason(asserted, load_ontology())
    return asserted, inferred, proofs


# --- Endpoints ------------------------------------------------------------------


@app.get("/health", response_model=Health)
def health() -> dict:
    """Liveness check. Touches neither Snowflake nor the LLM."""
    return {"status": "ok"}


AGENT_TIMEOUT_S = 60.0


@app.post("/agent", response_model=AgentAnswer)
async def ask_agent(body: AgentQuestion) -> dict:
    """Ask the grounded agent. 503 if the LLM is unreachable, 504 on timeout."""
    # Imported here: the agent's tools import this module (entity_reasoning).
    from medgraph.agent.agent import LLMConfig, answer

    try:
        # answer() is synchronous (blocking LLM + tool calls): run it in a worker
        # thread so the server stays responsive, and bound the total wait.
        return await asyncio.wait_for(asyncio.to_thread(answer, body.question), timeout=AGENT_TIMEOUT_S)
    except TimeoutError:
        raise HTTPException(
            status_code=504,
            detail=f"agent timed out after {AGENT_TIMEOUT_S:.0f}s (the local model may be overloaded)",
        ) from None
    except openai.APIConnectionError as exc:
        base_url = LLMConfig.from_env().base_url
        raise HTTPException(
            status_code=503,
            detail=f"agent unavailable: cannot reach the LLM at {base_url} ({exc}). Is Ollama running?",
        ) from None
    except openai.OpenAIError as exc:  # model missing, bad response, LLM-side timeout, ...
        raise HTTPException(status_code=503, detail=f"agent unavailable: {exc}") from None


@app.get("/entities/{class_name}")
def list_entities(
    class_name: str,
    limit: Annotated[int, Query(ge=1, le=repository.MAX_LIMIT)] = 50,
) -> list[dict]:
    """Entities of one class (id and label), up to ``limit``."""
    require_class(class_name)
    return repository.list_entities(class_name, limit)


@app.get("/entities/{class_name}/{entity_id}")
def get_entity(class_name: str, entity_id: EntityId) -> dict:
    """One entity with its attributes and its relationships in both directions; 404 if absent."""
    require_class(class_name)
    result = repository.get_entity(class_name, entity_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"{class_name} {entity_id} not found")
    return result


@app.get("/search")
def search(
    q: Annotated[str, Query(min_length=1, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=repository.MAX_LIMIT)] = 25,
) -> list[dict]:
    """Case-insensitive substring search over entity names and titles."""
    return repository.search(q, limit)


@app.get("/reason/{class_name}/{entity_id}")
def reason_about(class_name: str, entity_id: EntityId) -> dict:
    """Asserted and inferred facts where the entity is subject or object."""
    require_class(class_name)
    result = entity_reasoning(class_name, entity_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"{class_name} {entity_id} not found")
    return result


def entity_reasoning(class_name: str, entity_id: str) -> dict | None:
    """Facts about one entity from the local graph, or None if it is not asserted.

    Shared by the /reason endpoint and the agent's reason_about tool. Raises
    repository.UnknownClassError for a class outside the ontology mapping.
    """
    repository.class_info(class_name)
    asserted, _, proofs = knowledge_graph()
    node = instance_iri(class_name, entity_id)
    if (node, RDF.type, MED[class_name]) not in asserted:
        return None

    facts = sorted(
        set(asserted.triples((node, None, None))) | set(asserted.triples((None, None, node))),
        key=lambda t: tuple(str(x) for x in t),
    )
    inferred = [
        {
            "triple": triple_json(p["inferred"]),
            "rule": p["rule"],
            "from": [triple_json(t) for t in p["from"]],
            "axioms": [triple_json(t) for t in p["axioms"]],
        }
        for p in proofs
        if node in (p["inferred"][0], p["inferred"][2])
    ]
    return {
        "entity": curie(node),
        "asserted": [triple_json(t) for t in facts],
        "inferred": inferred,
    }
