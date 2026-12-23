"""MedGraph read-only API.

    uv run uvicorn medgraph.api.app:app --port 8000

One source, chosen by MEDGRAPH_SOURCE: ``snowflake`` (default; SELECT only
through the read-only role) or ``offline`` (an in-memory SQLite copy of the
seed-42 rows). At startup the API reads every table of that source, compares
it with the committed expected manifest and builds the RDF graph from those
same rows (medgraph.reconcile). Entity, search, reasoning and agent endpoints
serve only while that verification is ready; otherwise they answer 503 and
GET /ready reports why. There is no automatic fallback to another source.

GET /health is liveness only and touches nothing. POST /agent wraps the
grounded agent (medgraph.agent.agent.answer), which needs a local LLM (Ollama).
"""

from __future__ import annotations

import asyncio
import logging
import urllib.request
from contextlib import asynccontextmanager
from typing import Annotated, Any

import openai
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD
from rdflib.term import Node

from medgraph.api import repository
from medgraph.api.readiness import STATE, NotReady
from medgraph.graph.build_graph import ID_BASE, MED, instance_iri
from medgraph.graph.reasoner import Proof
from medgraph.verification.contracts import AgentResponse

ENTITY_ID_PATTERN = r"^[A-Z]+-[0-9]+$"
log = logging.getLogger("medgraph.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Verify the source once before serving. A failure does not stop the process: it closes the
    knowledge endpoints, and /ready explains."""
    result = await asyncio.to_thread(STATE.check, force=True)
    log.info("source verification: %s (%s)", result.status, result.source)
    yield


app = FastAPI(
    title="MedGraph API",
    version="0.2.0",
    description="Read-only access to the synthetic MedGraph field-service data and reasoner.",
    lifespan=lifespan,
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


class Readiness(BaseModel):
    """GET /ready: whether the knowledge endpoints serve, and the identity they serve.

    Safe metadata only: no host, account, user, role, connection string or stack trace.
    """

    status: str  # ready | mismatch | unavailable | unverified
    mode: str  # the configured source: snowflake | offline
    checked_at: str
    source_available: bool
    dataset: dict[str, Any] | None  # identity the API expects (from the committed manifest)
    found: dict[str, Any] | None  # content fingerprint read from the source, if it was read
    graph: dict[str, Any]
    validation: dict[str, Any] | None
    agent_runtime: dict[str, Any]
    reasons: list[str]


class AgentQuestion(BaseModel):
    """One natural-language question for the agent (1 to 500 characters)."""

    model_config = ConfigDict(extra="forbid")
    question: Annotated[str, Field(min_length=1, max_length=500)]


# POST /agent returns medgraph.verification.contracts.AgentResponse: the answer is
# rendered from verified claims only. The agent's internal fields (model_draft,
# withheld_draft: model text that was not verified) are deliberately not exposed.
AgentAnswer = AgentResponse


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


def knowledge_graph() -> tuple[Graph, Graph, list[Proof]]:
    """Asserted graph, inferred graph and proofs, built from the verified source rows.

    Raises NotReady (HTTP 503) unless the source matches the expected manifest.
    """
    return STATE.graph()


def require_ready() -> None:
    """Dependency for the knowledge endpoints: 503 unless the source is verified."""
    result = STATE.check()
    if not result.ready:
        raise NotReady(result)


Ready = Depends(require_ready)


@app.exception_handler(NotReady)
async def not_ready_handler(_request: Request, exc: NotReady) -> JSONResponse:
    status = exc.verification.status
    return JSONResponse(
        status_code=503,
        content={"detail": f"knowledge service not ready: source {status}. See GET /ready.",
                 "readiness": status},
    )


AGENT_PROBE_TIMEOUT_S = 1.0


def agent_runtime() -> dict[str, Any]:
    """Configured model and whether its endpoint answers. The endpoint address is not shown."""
    from medgraph.agent.agent import LLMConfig

    config = LLMConfig.from_env()
    try:
        with urllib.request.urlopen(config.base_url.rstrip("/") + "/models", timeout=AGENT_PROBE_TIMEOUT_S):
            reachable = True
    except Exception:  # noqa: BLE001 - any failure means not reachable; details are not exposed
        reachable = False
    return {"provider": "openai-compatible", "model": config.model,
            "status": "reachable" if reachable else "unreachable"}


def readiness_report() -> tuple[int, dict]:
    from medgraph import manifest as mf

    result = STATE.check()
    public = result.public()
    expected = None
    try:
        expected = mf.load_expected_manifest()
    except mf.ManifestError:
        pass
    graph = {"ready": result.ready}
    if result.ready:
        asserted, inferred, proofs = result.graph
        graph |= {"asserted": len(asserted), "inferred": len(inferred),
                  "fingerprint": public["dataset"]["graph_fingerprint"]}
    body = {
        "status": result.status,
        "mode": result.source,
        "checked_at": result.checked_at,
        "source_available": public["found"] is not None,
        "dataset": public["dataset"],
        "found": public["found"],
        "graph": graph,
        "validation": None if expected is None else {
            "status": expected["validation"]["status"],
            "scope": "expected dataset, checked when the manifest was written",
        },
        "agent_runtime": agent_runtime(),
        "reasons": public["reasons"],
    }
    return (200 if result.ready else 503), body


# --- Endpoints ------------------------------------------------------------------


@app.get("/health", response_model=Health)
def health() -> dict:
    """Liveness check. Touches neither the data source nor the LLM. Readiness is GET /ready."""
    return {"status": "ok"}


@app.get("/ready", response_model=Readiness, responses={503: {"model": Readiness}})
def ready() -> JSONResponse:
    """Readiness: 200 when the source is verified as the expected dataset, 503 otherwise."""
    code, body = readiness_report()
    return JSONResponse(status_code=code, content=Readiness(**body).model_dump())


AGENT_TIMEOUT_S = 60.0


@app.post("/agent", response_model=AgentAnswer, dependencies=[Ready])
async def ask_agent(body: AgentQuestion) -> AgentResponse:
    """Ask the agent. The answer holds verified claims only (ADR 0007); ``grounded``
    is the legacy ID check, not a correctness flag. 503 if the LLM is unreachable,
    504 on timeout."""
    # Imported here: the agent's tools import this module (entity_reasoning).
    from medgraph.agent.agent import LLMConfig, answer

    try:
        # answer() is synchronous (blocking LLM + tool calls): run it in a worker
        # thread so the server stays responsive, and bound the total wait.
        result = await asyncio.wait_for(asyncio.to_thread(answer, body.question), timeout=AGENT_TIMEOUT_S)
        return AgentResponse(**{k: result[k] for k in AgentResponse.model_fields if k in result})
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


@app.get("/entities/{class_name}", dependencies=[Ready])
def list_entities(
    class_name: str,
    limit: Annotated[int, Query(ge=1, le=repository.MAX_LIMIT)] = 50,
) -> list[dict]:
    """Entities of one class (id and label), up to ``limit``."""
    require_class(class_name)
    return repository.list_entities(class_name, limit)


@app.get("/entities/{class_name}/{entity_id}", dependencies=[Ready])
def get_entity(class_name: str, entity_id: EntityId) -> dict:
    """One entity with its attributes and its relationships in both directions; 404 if absent."""
    require_class(class_name)
    result = repository.get_entity(class_name, entity_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"{class_name} {entity_id} not found")
    return result


@app.get("/search", dependencies=[Ready])
def search(
    q: Annotated[str, Query(min_length=1, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=repository.MAX_LIMIT)] = 25,
) -> list[dict]:
    """Case-insensitive substring search over entity names and titles."""
    return repository.search(q, limit)


@app.get("/reason/{class_name}/{entity_id}", dependencies=[Ready])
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
