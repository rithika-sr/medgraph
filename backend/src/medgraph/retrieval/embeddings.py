"""Text embeddings behind a provider-independent interface.

``Embedder`` is the contract: an identity (provider, model, digest,
dimensions, normalization, task prefixes) and ``embed(texts, task)``. The one
implementation, ``OllamaEmbedder``, calls a local Ollama server through the
OpenAI-compatible client the agent already uses. It refuses any host other
than the loopback interface, so no text leaves the machine.

nomic-embed-text expects a task prefix on every input: ``search_document:``
for indexed passages and ``search_query:`` for queries. ``clustering:`` and
``classification:`` are kept for the later question-intelligence work.

Vectors are L2-normalised here, whatever the server returns, so cosine
similarity is a dot product.
"""

from __future__ import annotations

import json
import math
import os
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Protocol
from urllib.parse import urlparse

Task = Literal["document", "query", "clustering", "classification"]
NOMIC_PREFIXES: dict[str, str] = {"document": "search_document: ", "query": "search_query: ",
                                  "clustering": "clustering: ", "classification": "classification: "}
DEFAULT_MODEL = "nomic-embed-text:v1.5"
DEFAULT_URL = "http://127.0.0.1:11434"
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
BATCH = 32
MAX_CHARS = 4000  # well inside the model's 2,048-token context for this corpus; longer text is refused


class EmbeddingUnavailable(RuntimeError):
    """The embedding model cannot be reached or returned something unusable."""


@dataclass(frozen=True)
class EmbedderIdentity:
    provider: str
    model: str
    digest: str
    dimensions: int
    normalization: str
    prefixes: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class Embedder(Protocol):
    @property
    def identity(self) -> EmbedderIdentity: ...

    def embed(self, texts: list[str], task: Task) -> list[list[float]]: ...


def normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector))
    if norm == 0 or not math.isfinite(norm):
        raise EmbeddingUnavailable("the model returned a zero or non-finite vector")
    return [x / norm for x in vector]


def dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


class OllamaEmbedder:
    """nomic-embed-text on a local Ollama server. Reads EMBED_BASE_URL and EMBED_MODEL."""

    def __init__(self, model: str | None = None, base_url: str | None = None, timeout: float = 30.0) -> None:
        self.model = model or os.environ.get("EMBED_MODEL", DEFAULT_MODEL)
        self.base_url = (base_url or os.environ.get("EMBED_BASE_URL", DEFAULT_URL)).rstrip("/")
        host = urlparse(self.base_url).hostname
        if host not in LOOPBACK:
            raise ValueError(f"embedding server must be on the loopback interface, not {host!r}")
        if ":" not in self.model:
            raise ValueError("name the model with an explicit tag, e.g. nomic-embed-text:v1.5")
        self.timeout = timeout
        self._identity: EmbedderIdentity | None = None
        self._client: Any = None

    def _digest(self) -> str:
        try:
            with urllib.request.urlopen(self.base_url + "/api/tags", timeout=self.timeout) as response:
                models = json.load(response).get("models", [])
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise EmbeddingUnavailable(f"cannot reach the embedding server at {self.base_url} ({exc})") from exc
        for m in models:
            if m.get("name") == self.model or m.get("model") == self.model:
                return str(m.get("digest"))
        raise EmbeddingUnavailable(f"model {self.model} is not installed on the embedding server")

    @property
    def identity(self) -> EmbedderIdentity:
        if self._identity is None:
            digest = self._digest()
            dims = len(self._raw(["search_query: dimension probe"])[0])
            self._identity = EmbedderIdentity("ollama", self.model, digest, dims, "l2, applied by MedGraph",
                                              dict(NOMIC_PREFIXES))
        return self._identity

    def _raw(self, inputs: list[str]) -> list[list[float]]:
        from openai import OpenAI, OpenAIError

        if self._client is None:
            self._client = OpenAI(base_url=self.base_url + "/v1", api_key="unused", timeout=self.timeout,
                                  max_retries=0)
        try:
            response = self._client.embeddings.create(model=self.model, input=inputs)
        except OpenAIError as exc:
            raise EmbeddingUnavailable(f"embedding request failed ({type(exc).__name__}: {exc})") from exc
        vectors = [d.embedding for d in sorted(response.data, key=lambda d: d.index)]
        if len(vectors) != len(inputs):
            raise EmbeddingUnavailable("the model returned a different number of vectors than inputs")
        return vectors

    def embed(self, texts: list[str], task: Task) -> list[list[float]]:
        if task not in NOMIC_PREFIXES:
            raise ValueError(f"unknown task {task!r}")
        clean = [t.strip() for t in texts]
        if any(not t for t in clean):
            raise ValueError("cannot embed empty text")
        if any(len(t) > MAX_CHARS for t in clean):
            raise ValueError(f"text longer than {MAX_CHARS} characters")
        dims = self.identity.dimensions
        out: list[list[float]] = []
        for start in range(0, len(clean), BATCH):
            batch = [NOMIC_PREFIXES[task] + t for t in clean[start:start + BATCH]]
            for v in self._raw(batch):
                if len(v) != dims:
                    raise EmbeddingUnavailable(f"expected {dims} dimensions, got {len(v)}")
                out.append(normalize(v))
        return out
