"""POST /agent tests.

Offline tests (always run) replace the agent's answer() so no LLM is needed:
request validation, error mapping (503/504), response shape and CORS.

Live tests call the real agent on local Ollama (and, through its tools,
Snowflake as MEDGRAPH_READER). They are skipped unless MEDGRAPH_LLM_IT=1.
"""

import os
import re
import time

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from medgraph.agent import agent as agent_module
from medgraph.api import app as app_module
from medgraph.api.app import app

client = TestClient(app)

live_llm = pytest.mark.skipif(
    os.environ.get("MEDGRAPH_LLM_IT") != "1",
    reason="live LLM test: set MEDGRAPH_LLM_IT=1 (needs local Ollama)",
)

NOT_FOUND = re.compile(
    r"not found|don't know|do not know|does not exist|doesn't exist|no (such|record|information|data)"
    r"|could ?n[o']t find|unable to find|no entity",
    re.IGNORECASE,
)


def agent_result(**overrides):
    """A full AgentResponse-shaped result, as agent.answer() returns it (Mission 04 contract)."""
    base = {
        "response_status": "insufficient_evidence",
        "answer": "I don't know.",
        "claims": [],
        "citations": [],
        "verification_summary": {"proposed": 0, "supported": 0, "withheld": 0, "by_status": {},
                                 "verifier": "claim-verifier/1"},
        "limitations": [],
        "dataset_identity": None,
        "trace": [],
        "steps": 1,
        "grounded": True,
    }
    return {**base, **overrides}


@pytest.fixture
def no_model(monkeypatch):
    """Fail the test if the agent (and so the model) is ever called."""
    def boom(*args, **kwargs):
        raise AssertionError("the agent must not run for an invalid request")

    monkeypatch.setattr(agent_module, "answer", boom)


# --- Offline: validation never reaches the model ---------------------------------


@pytest.mark.parametrize("body", [
    {},
    {"question": ""},
    {"question": "x" * 501},
    {"question": 42},
    {"question": "Is FSE-001 a Person?", "sql": "SELECT 1"},  # extra key
    {"question": "Is FSE-001 a Person?", "max_steps": 50},  # agent settings are not client-controlled
])
def test_agent_endpoint_rejects_invalid_body_without_calling_the_model(no_model, body):
    response = client.post("/agent", json=body)
    assert response.status_code == 422, response.text


def test_agent_endpoint_rejects_non_json_without_calling_the_model(no_model):
    response = client.post("/agent", content="question=hi", headers={"Content-Type": "text/plain"})
    assert response.status_code == 422


def test_agent_endpoint_accepts_a_500_character_question(monkeypatch):
    monkeypatch.setattr(agent_module, "answer", lambda q: agent_result(answer="ok"))
    assert client.post("/agent", json={"question": "x" * 500}).status_code == 200


# --- Offline: response shape and error mapping ----------------------------------


def test_agent_endpoint_returns_the_cli_shape_without_internal_fields(monkeypatch):
    def fake_answer(question):
        return agent_result(
            trace=[{"tool": "get_entity", "args": {"class_name": "Part", "entity_id": "PART-0001"},
                    "result": {"found": True}}],
            steps=2,
            grounded=False,
            withheld_draft="PART-9999 is great",  # ungrounded: must not reach clients
            model_draft="PART-9999 is great",  # unverified model text: must not reach clients
            run={"repair_used": False},  # internal counters: must not reach clients
        )

    monkeypatch.setattr(agent_module, "answer", fake_answer)
    response = client.post("/agent", json={"question": "anything"})
    assert response.status_code == 200
    body = response.json()
    # agent-response/3 (Mission 05A) adds route, question, relevance, completeness and execution, all optional.
    assert set(body) == {"response_status", "answer", "claims", "citations", "verification_summary",
                         "limitations", "dataset_identity", "trace", "steps", "grounded",
                         "route", "question", "relevance", "completeness", "execution"}
    assert body["grounded"] is False and body["steps"] == 2
    assert body["trace"][0]["tool"] == "get_entity"
    assert "PART-9999" not in response.text


def test_agent_endpoint_returns_503_when_the_llm_is_unreachable(monkeypatch):
    def unreachable(question):
        raise openai.APIConnectionError(request=httpx.Request("POST", "http://localhost:11434/v1/chat/completions"))

    monkeypatch.setattr(agent_module, "answer", unreachable)
    response = client.post("/agent", json={"question": "Is FSE-001 a Person?"})
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail.startswith("agent unavailable: cannot reach the LLM")
    assert "Is Ollama running?" in detail
    assert "Traceback" not in response.text


def test_agent_endpoint_returns_503_for_other_llm_errors(monkeypatch):
    def model_missing(question):
        raise openai.NotFoundError(
            "model 'qwen2.5:7b' not found",
            response=httpx.Response(404, request=httpx.Request("POST", "http://localhost:11434/v1")),
            body=None,
        )

    monkeypatch.setattr(agent_module, "answer", model_missing)
    response = client.post("/agent", json={"question": "Is FSE-001 a Person?"})
    assert response.status_code == 503
    assert response.json()["detail"].startswith("agent unavailable: ")
    assert "not found" in response.json()["detail"]


def test_agent_endpoint_returns_504_on_timeout(monkeypatch):
    def slow(question):
        time.sleep(0.5)
        return agent_result(answer="late")

    monkeypatch.setattr(agent_module, "answer", slow)
    monkeypatch.setattr(app_module, "AGENT_TIMEOUT_S", 0.05)
    response = client.post("/agent", json={"question": "Is FSE-001 a Person?"})
    assert response.status_code == 504
    assert response.json()["detail"].startswith("agent timed out after")


def test_agent_endpoint_cors_allows_post_only_from_the_frontend_origin():
    preflight = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
    ok = client.options("/agent", headers={"Origin": "http://localhost:3000", **preflight})
    assert ok.status_code == 200
    assert ok.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "POST" in ok.headers["access-control-allow-methods"]
    other = client.options("/agent", headers={"Origin": "http://evil.example", **preflight})
    assert "access-control-allow-origin" not in other.headers


# --- Live: local Ollama (+ Snowflake through the tools) -------------------------


@live_llm
def test_live_agent_endpoint_answers_person_question_grounded():
    response = client.post("/agent", json={"question": "Is FSE-001 a Person?"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["grounded"] is True, body
    assert {t["tool"] for t in body["trace"]} & {"reason_about", "get_relationship"}, body
    assert re.search(r"\byes\b", body["answer"], re.IGNORECASE), body


@live_llm
def test_live_agent_endpoint_does_not_fabricate_for_missing_entity():
    response = client.post("/agent", json={"question": "Tell me about SYS-999"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert NOT_FOUND.search(body["answer"]), body
    assert set(re.findall(r"\b[A-Z]{2,5}-\d{3,4}\b", body["answer"])) <= {"SYS-999"}, body
    lookups = [t for t in body["trace"] if t["tool"] in ("get_entity", "reason_about", "get_relationship")]
    assert lookups and all(t["result"]["found"] is False for t in lookups if "result" in t), body
