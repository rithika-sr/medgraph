"""Agent tests.

Offline tests (always run): tool schemas and validation, plus the agent loop
driven by a scripted fake client, so no LLM and no Snowflake are needed.

Live tests hit the local Ollama server (and, through the tools, Snowflake as
MEDGRAPH_READER). They are skipped unless MEDGRAPH_LLM_IT=1.
"""

import json
import os
import re
from types import SimpleNamespace

import pytest

from medgraph.agent import agent as agent_module
from medgraph.agent import tools
from medgraph.agent.agent import LLMConfig, answer
from medgraph.agent.tools import ToolArgumentError, openai_tool_schemas

live_llm = pytest.mark.skipif(
    os.environ.get("MEDGRAPH_LLM_IT") != "1",
    reason="live LLM test: set MEDGRAPH_LLM_IT=1 (needs local Ollama)",
)

SYS_005_PARTS = {f"PART-00{n}" for n in range(23, 29)}  # seed 42: PART-0023..PART-0028
NOT_FOUND = re.compile(
    r"not found|don't know|do not know|does not exist|doesn't exist|no (such|record|information|data)"
    r"|could ?n[o']t find|unable to find|no entity",
    re.IGNORECASE,
)


# --- Offline: tool registry -------------------------------------------------------


def test_tool_registry_exposes_valid_openai_schemas_and_forbids_extra_keys():
    schemas = openai_tool_schemas()
    assert [s["function"]["name"] for s in schemas] == [
        "search_entities", "get_entity", "reason_about", "list_entities",
    ]
    for schema in schemas:
        assert schema["type"] == "function"
        fn = schema["function"]
        assert fn["description"]
        params = fn["parameters"]
        assert params["type"] == "object"
        assert params["additionalProperties"] is False
        assert set(params["required"]) <= set(params["properties"])
        json.dumps(schema)  # serialisable as sent to the model

    for tool in tools.TOOLS.values():
        valid = {"search_entities": {"query": "pump"},
                 "list_entities": {"class_name": "Part"}}.get(
            tool.name, {"class_name": "Part", "entity_id": "PART-0001"})
        tool.parse(valid)
        with pytest.raises(ToolArgumentError, match="Extra inputs are not permitted"):
            tool.parse({**valid, "sql": "SELECT 1"})


@pytest.mark.parametrize("raw", [
    {"class_name": "Spaceship", "entity_id": "SYS-001"},
    {"class_name": "Part", "entity_id": "PART-1; DROP TABLE x"},
    {"class_name": "Part"},
    "not json",
    "[1, 2]",
])
def test_invalid_args_never_reach_the_repository(monkeypatch, raw):
    def boom(*args, **kwargs):
        raise AssertionError("repository must not be called with invalid input")

    monkeypatch.setattr(tools.repository, "get_entity", boom)
    with pytest.raises(ToolArgumentError):
        tool = tools.get_tool("get_entity")
        tool.run(tool.parse(raw))


def test_unknown_tool_is_rejected():
    with pytest.raises(ToolArgumentError, match="unknown tool"):
        tools.get_tool("run_sql")


def test_limits_are_capped():
    with pytest.raises(ToolArgumentError):
        tools.get_tool("search_entities").parse({"query": "x", "limit": 11})
    with pytest.raises(ToolArgumentError):
        tools.get_tool("list_entities").parse({"class_name": "Part", "limit": 21})


# --- Offline: agent loop with a scripted fake client ---------------------------


def tool_call_message(name, arguments, call_id="call-1"):
    call = SimpleNamespace(id=call_id, function=SimpleNamespace(name=name, arguments=arguments))
    return SimpleNamespace(content="", tool_calls=[call])


def text_message(text):
    return SimpleNamespace(content=text, tool_calls=None)


class ScriptedClient:
    """Mimics client.chat.completions.create, replaying scripted messages."""

    def __init__(self, messages):
        self._messages = list(messages)
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=self._messages.pop(0))])


CONFIG = LLMConfig(base_url="http://fake", model="fake", api_key="fake")


def test_agent_handles_repeated_bad_tool_args_without_crashing():
    client = ScriptedClient([
        tool_call_message("get_entity", '{"class_name": "Spaceship", "entity_id": "SYS-005"}'),
        tool_call_message("get_entity", '{"class_name": "ProductSystem", "entity_id": "sys five"}'),
        text_message("SYS-005 has PART-0023."),  # never reached
    ])
    result = answer("What parts does SYS-005 have?", client=client, config=CONFIG)
    assert result["answer"].startswith("I don't know.")
    assert [("error" in t) for t in result["trace"]] == [True, True]
    # the first error was fed back to the model once, as a tool message
    fed_back = [m for m in client.requests[1]["messages"] if m["role"] == "tool"]
    assert "Invalid arguments" in fed_back[0]["content"]
    assert len(client.requests) == 2  # gave up instead of continuing


def test_agent_recovers_after_one_bad_tool_call(monkeypatch):
    monkeypatch.setattr(tools, "entity_reasoning", lambda c, i: {
        "entity": f"id:{c}/{i}",
        "asserted": [{"s": f"id:{c}/{i}", "p": "rdf:type", "o": f"med:{c}"}],
        "inferred": [],
    })
    client = ScriptedClient([
        tool_call_message("reason_about", '{"class_name": "Person", "entity_id": "FSE-001"}'),
        tool_call_message("reason_about", '{"class_name": "FieldServiceEngineer", "entity_id": "FSE-001"}'),
        text_message("FSE-001 is a FieldServiceEngineer."),
    ])
    result = answer("What is FSE-001?", client=client, config=CONFIG)
    assert result["answer"] == "FSE-001 is a FieldServiceEngineer."
    assert result["grounded"] is True
    assert "error" in result["trace"][0] and "result" in result["trace"][1]


def test_grounding_guard_withholds_ids_no_tool_returned():
    client = ScriptedClient([text_message("SYS-005 depends on PART-0999.")])
    result = answer("What does SYS-005 depend on?", client=client, config=CONFIG)
    assert result["grounded"] is False
    assert result["answer"].startswith("I don't know.")
    assert "PART-0999" in result["answer"] and result["withheld_draft"] == "SYS-005 depends on PART-0999."


def test_agent_uses_plain_openai_request():
    client = ScriptedClient([text_message("I don't know.")])
    answer("hello", client=client, config=CONFIG)
    request = client.requests[0]
    assert request["temperature"] == 0
    assert request["tools"] == openai_tool_schemas()
    assert set(request) == {"model", "messages", "tools", "temperature"}  # no vendor-only fields
    assert request["messages"][0]["content"] == agent_module.SYSTEM_PROMPT


# --- Live: local Ollama (+ Snowflake through the tools) -------------------------


def tools_used(result):
    return {t["tool"] for t in result["trace"]}


@live_llm
def test_live_agent_answers_parts_question_with_real_ids():
    result = answer("What parts does SYS-005 depend on?")
    mentioned = set(re.findall(r"PART-\d{4}", result["answer"]))
    assert mentioned & SYS_005_PARTS, result
    assert mentioned <= SYS_005_PARTS, result  # no parts from other systems
    assert tools_used(result) & {"get_entity", "reason_about"}, result
    assert result["grounded"] is True


@live_llm
def test_live_agent_uses_inferred_facts_for_person_question():
    result = answer("Is FSE-001 a Person?")
    assert re.search(r"\byes\b", result["answer"], re.IGNORECASE), result
    assert "reason_about" in tools_used(result), result
    assert result["grounded"] is True


@live_llm
def test_live_agent_does_not_fabricate_for_missing_entity():
    result = answer("Tell me about SYS-999")
    assert NOT_FOUND.search(result["answer"]), result
    # no other entity is named: nothing was made up
    assert set(re.findall(r"\b[A-Z]{2,5}-\d{3,4}\b", result["answer"])) <= {"SYS-999"}, result
    lookups = [t for t in result["trace"] if t["tool"] in ("get_entity", "reason_about")]
    assert lookups, result
    assert all(t.get("result", {}).get("found") is False for t in lookups if "result" in t), result
