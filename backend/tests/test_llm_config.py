"""Offline tests for the provider-agnostic LLM configuration."""

from __future__ import annotations

import pytest

from medgraph.agent import agent
from medgraph.agent.agent import LLMConfig, make_client

LLM_VARS = ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY")


@pytest.fixture
def clean_env(monkeypatch, tmp_path):
    monkeypatch.setattr(agent, "ENV_FILE", tmp_path / "missing.env")
    for name in LLM_VARS:
        monkeypatch.delenv(name, raising=False)


def test_defaults_target_local_ollama(clean_env):
    config = LLMConfig.from_env()
    assert config.base_url == "http://localhost:11434/v1"
    assert config.model == "qwen2.5:7b"
    assert config.api_key  # the SDK refuses an empty key


def test_environment_overrides_every_setting(clean_env, monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example.test/v1")
    monkeypatch.setenv("LLM_MODEL", "some-hosted-model")
    monkeypatch.setenv("LLM_API_KEY", "fake")
    assert LLMConfig.from_env() == LLMConfig("https://llm.example.test/v1", "some-hosted-model", "fake")


def test_empty_key_falls_back_to_a_placeholder(clean_env, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    assert LLMConfig.from_env().api_key == "unused"


def test_make_client_uses_the_configured_endpoint():
    client = make_client(LLMConfig("http://localhost:9/v1", "m", "fake"))
    assert str(client.base_url).rstrip("/") == "http://localhost:9/v1"
    assert client.timeout == 120
