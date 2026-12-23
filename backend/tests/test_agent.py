"""Agent tests.

Offline tests (always run): tool schemas and validation, plus the agent loop
driven by a scripted fake client, so no LLM and no Snowflake are needed.

Live tests hit the local Ollama server (and, through the tools, Snowflake as
MEDGRAPH_READER). They are skipped unless MEDGRAPH_LLM_IT=1.
"""

import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from rdflib import OWL, RDF, Graph

from medgraph.agent import agent as agent_module
from medgraph.agent import tools
from medgraph.agent.agent import LLMConfig, answer
from medgraph.agent.tools import ToolArgumentError, openai_tool_schemas

live_llm = pytest.mark.skipif(
    os.environ.get("MEDGRAPH_LLM_IT") != "1",
    reason="live LLM test: set MEDGRAPH_LLM_IT=1 (needs local Ollama)",
)

ONTOLOGY_FILE = Path(__file__).resolve().parents[2] / "ontology" / "medgraph.ttl"
SYS_005_PARTS = {f"PART-00{n}" for n in range(23, 29)}  # seed 42: PART-0023..PART-0028
# seed 42: PART-0004 dependsOn PART-0005 (asserted) -> PART-0001 (inferred, R1);
# PART-0002 and PART-0006 depend ON PART-0004 (the wrong direction for the question).
PART_0004_DEPENDS_ON = {"PART-0005", "PART-0001"}
PART_0004_DEPENDED_ON_BY = {"PART-0002", "PART-0006"}
NOT_FOUND = re.compile(
    r"not found|don't know|do not know|does not exist|doesn't exist|no (such|record|information|data)"
    r"|could ?n[o']t find|unable to find|no entity",
    re.IGNORECASE,
)


# --- Offline: tool registry -------------------------------------------------------


def test_tool_registry_exposes_valid_openai_schemas_and_forbids_extra_keys():
    schemas = openai_tool_schemas()
    assert [s["function"]["name"] for s in schemas] == [
        "search_entities", "get_entity", "reason_about", "get_relationship", "list_entities", "search_knowledge",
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
                 "search_knowledge": {"query": "tube overheating warning"},
                 "list_entities": {"class_name": "Part"},
                 "get_relationship": {"class_name": "Part", "entity_id": "PART-0001",
                                      "predicate": "med:dependsOn", "direction": "outgoing"}}.get(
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


def test_relationship_predicates_match_ontology_object_properties_exactly():
    g = Graph().parse(ONTOLOGY_FILE, format="turtle")
    ontology = {g.namespace_manager.curie(p) for p in g.subjects(RDF.type, OWL.ObjectProperty)}
    # Adding a relationship to the ontology must force an update of the tool's enum.
    assert set(tools.RELATIONSHIP_PREDICATES) == ontology
    assert len(tools.RELATIONSHIP_PREDICATES) == len(set(tools.RELATIONSHIP_PREDICATES))
    schema = tools.get_tool("get_relationship").openai_schema()["function"]["parameters"]
    assert set(schema["properties"]["predicate"]["enum"]) == ontology


@pytest.mark.parametrize("raw, field", [
    ({"predicate": "med:likes", "direction": "outgoing"}, "predicate"),
    ({"predicate": "med:dependsOn", "direction": "sideways"}, "direction"),
])
def test_get_relationship_rejects_bad_predicate_or_direction(raw, field):
    with pytest.raises(ToolArgumentError, match=field):
        tools.get_tool("get_relationship").parse({"class_name": "Part", "entity_id": "PART-0004", **raw})


FAKE_REASONING = {
    "entity": "id:Part/PART-0004",
    "asserted": [
        {"s": "id:Part/PART-0004", "p": "med:dependsOn", "o": "id:Part/PART-0005"},
        {"s": "id:Part/PART-0002", "p": "med:dependsOn", "o": "id:Part/PART-0004"},
        {"s": "id:Part/PART-0004", "p": "med:partOf", "o": "id:ProductSystem/SYS-001"},
    ],
    "inferred": [{
        "triple": {"s": "id:Part/PART-0004", "p": "med:dependsOn", "o": "id:Part/PART-0001"},
        "rule": "R1",
        "from": [{"s": "id:Part/PART-0004", "p": "med:dependsOn", "o": "id:Part/PART-0005"},
                 {"s": "id:Part/PART-0005", "p": "med:dependsOn", "o": "id:Part/PART-0001"}],
    }],
}


def test_reason_about_labels_every_fact_by_predicate_and_direction(monkeypatch):
    monkeypatch.setattr(tools, "entity_reasoning", lambda c, i: FAKE_REASONING)
    out = tools.get_tool("reason_about")(class_name="Part", entity_id="PART-0004")
    deps = out["facts_by_predicate"]["med:dependsOn"]
    assert [f["fact"] for f in deps["outgoing"]] == [
        "id:Part/PART-0004 med:dependsOn id:Part/PART-0005",
        "id:Part/PART-0004 med:dependsOn id:Part/PART-0001",
    ]
    assert deps["outgoing"][1]["source"] == "inferred" and deps["outgoing"][1]["rule"] == "R1"
    assert [f["fact"] for f in deps["incoming"]] == ["id:Part/PART-0002 med:dependsOn id:Part/PART-0004"]
    assert "med:partOf" in out["facts_by_predicate"]  # no fact is dropped
    assert "med:hasPart" in out["no_facts_for"] and "med:dependsOn" not in out["no_facts_for"]


def test_get_relationship_direction_defaults_to_both():
    args = tools.get_tool("get_relationship").parse(
        {"class_name": "Part", "entity_id": "PART-0004", "predicate": "med:dependsOn"})
    assert args.direction == "both"


def test_get_relationship_outgoing_and_incoming_are_disjoint_and_correct_for_part_0004():
    # Pure tool test on the real seed-42 graph (built locally; no LLM, no Snowflake).
    rel = tools.get_tool("get_relationship")
    query = {"class_name": "Part", "entity_id": "PART-0004", "predicate": "med:dependsOn"}
    out = rel(**query, direction="outgoing")
    inc = rel(**query, direction="incoming")
    both = rel(**query, direction="both")
    out_facts = {f["fact"] for f in out["outgoing"]}
    inc_facts = {f["fact"] for f in inc["incoming"]}
    assert out_facts == {
        "id:Part/PART-0004 med:dependsOn id:Part/PART-0005",  # asserted
        "id:Part/PART-0004 med:dependsOn id:Part/PART-0001",  # inferred (R1, transitive)
    }
    assert inc_facts == {
        "id:Part/PART-0002 med:dependsOn id:Part/PART-0004",
        "id:Part/PART-0006 med:dependsOn id:Part/PART-0004",
    }
    assert out_facts.isdisjoint(inc_facts)
    assert "incoming" not in out and "outgoing" not in inc
    assert {f["source"] for f in out["outgoing"]} == {"asserted", "inferred"}
    assert {f["fact"] for f in both["outgoing"]} == out_facts
    assert {f["fact"] for f in both["incoming"]} == inc_facts


def test_get_relationship_returns_only_the_direction_asked_or_says_none(monkeypatch):
    monkeypatch.setattr(tools, "entity_reasoning", lambda c, i: FAKE_REASONING)
    rel = tools.get_tool("get_relationship")
    out = rel(class_name="Part", entity_id="PART-0004", predicate="med:dependsOn", direction="outgoing")
    assert [f["fact"] for f in out["outgoing"]] == [
        "id:Part/PART-0004 med:dependsOn id:Part/PART-0005",
        "id:Part/PART-0004 med:dependsOn id:Part/PART-0001",
    ]
    assert "incoming" not in out and "PART-0002" not in json.dumps(out)
    inc = rel(class_name="Part", entity_id="PART-0004", predicate="med:dependsOn", direction="incoming")
    assert [f["fact"] for f in inc["incoming"]] == ["id:Part/PART-0002 med:dependsOn id:Part/PART-0004"]
    assert "outgoing" not in inc
    both = rel(class_name="Part", entity_id="PART-0004", predicate="med:dependsOn", direction="both")
    assert len(both["outgoing"]) == 2 and len(both["incoming"]) == 1
    none = rel(class_name="Part", entity_id="PART-0004", predicate="med:supersedes", direction="outgoing")
    assert none["outgoing_note"].startswith("id:Part/PART-0004 has NO outgoing med:supersedes facts")
    assert "outgoing" not in none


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
    result = answer("What parts does SYS-005 have?", client=client, config=CONFIG, route=False)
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
        # Mission 04: the final message is an answer plan, not prose (ADR 0007).
        text_message(json.dumps({"status": "answer", "claims": [
            {"type": "classification", "subject": "FSE-001", "object": "med:FieldServiceEngineer",
             "basis": "stated"}]})),
    ])
    result = answer("What is FSE-001?", client=client, config=CONFIG, route=False)
    assert result["answer"] == "Mateo Haddad (FSE-001) is a FieldServiceEngineer."  # template, not model text
    assert result["response_status"] == "answered"
    assert [c["status"] for c in result["claims"]] == ["supported"]
    assert result["grounded"] is True
    assert "error" in result["trace"][0] and "result" in result["trace"][1]


def test_grounding_guard_withholds_ids_no_tool_returned():
    client = ScriptedClient([text_message("SYS-005 depends on PART-0999.")])
    result = answer("What does SYS-005 depend on?", client=client, config=CONFIG, route=False)
    assert result["grounded"] is False
    assert result["answer"].startswith("I don't know.")
    assert "PART-0999" in result["answer"] and result["withheld_draft"] == "SYS-005 depends on PART-0999."


def test_agent_uses_plain_openai_request():
    client = ScriptedClient([text_message("I don't know.")])
    answer("hello", client=client, config=CONFIG, route=False)
    request = client.requests[0]
    assert request["temperature"] == 0
    assert request["tools"] == openai_tool_schemas()
    # No vendor-only fields. ``timeout`` is the SDK's per-request time limit (Mission 05A deadline), not a body field.
    assert set(request) == {"model", "messages", "tools", "temperature", "timeout"}
    assert 0 < request["timeout"] <= agent_module.DEADLINE_S
    assert request["messages"][0]["content"] == agent_module.SYSTEM_PROMPT


# --- Live: local Ollama (+ Snowflake through the tools) -------------------------


def tools_used(result):
    return {t["tool"] for t in result["trace"]}


def part_ids(text):
    return set(re.findall(r"PART-\d{4}", text))


@live_llm
def test_live_agent_does_not_present_system_parts_as_dependencies():
    result = answer("What parts does SYS-005 depend on?")
    # SYS-005 is a ProductSystem: it has hasPart members but NO dependsOn facts.
    assert not part_ids(result["answer"]) & SYS_005_PARTS, result
    assert re.search(r"\bno\b|not|none", result["answer"], re.IGNORECASE), result
    assert result["grounded"] is True
    asked = [t for t in result["trace"] if t["tool"] == "get_relationship"]
    assert asked and all(t["args"]["predicate"] == "med:dependsOn" for t in asked), result


@live_llm
def test_live_agent_lists_system_parts_for_composition_question():
    result = answer("What are the parts of SYS-005?")
    assert part_ids(result["answer"]) == SYS_005_PARTS, result
    assert result["grounded"] is True


@live_llm
def test_live_agent_follows_transitive_dependencies_in_the_right_direction():
    result = answer("What does PART-0004 depend on?")
    mentioned = part_ids(result["answer"]) - {"PART-0004"}
    assert mentioned == PART_0004_DEPENDS_ON, result  # stated 0005 + inferred 0001
    assert not mentioned & PART_0004_DEPENDED_ON_BY, result
    assert result["grounded"] is True


@live_llm
def test_live_agent_answers_what_depends_on_a_part_with_incoming_facts():
    result = answer("What depends on PART-0004?")
    mentioned = part_ids(result["answer"]) - {"PART-0004"}
    assert mentioned == PART_0004_DEPENDED_ON_BY, result  # PART-0002, PART-0006
    assert not mentioned & PART_0004_DEPENDS_ON, result  # 0005/0001 are its own dependencies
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
