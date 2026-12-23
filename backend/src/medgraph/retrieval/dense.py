"""Dense retrieval: cosine similarity between a query embedding and cached passage embeddings.

The passages are the BM25 index's passages (a section with its document
title), or whole documents for the article-level variant. Their embeddings
are computed once by ``build`` and saved as a JSON artifact under
``data/indexes/dense/``; the API and the evaluation load it and embed only the
query. For 165 sections a plain list of vectors and a dot product are enough;
there is no vector database.

The artifact is refused (``IndexIncompatible``) when its dataset fingerprint,
its passages, its embedding model or digest, its dimensions or its own
fingerprint do not match. A stale index is never used silently.

    uv run python -m medgraph.retrieval.dense build      # needs the local embedding model
    uv run python -m medgraph.retrieval.dense check      # offline: artifact against the dataset
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import OrderedDict
from pathlib import Path
from typing import Any, Literal

from medgraph.retrieval.contracts import Candidate, Provenance, Query, RetrievalRun, Scope, in_scope, rank
from medgraph.retrieval.embeddings import Embedder, EmbeddingUnavailable, dot, normalize
from medgraph.retrieval.lexical import passages_fingerprint
from medgraph.understanding.retrieval import Passage, SectionIndex

FORMAT = "medgraph-dense-index/1"
REPO = Path(__file__).resolve().parents[4]
INDEX_DIR = REPO / "data" / "indexes" / "dense"
DECIMALS = 7  # stored precision; vectors are re-normalised on load
QUERY_CACHE = 512
Unit = Literal["section", "document"]
DOCUMENT_SECTION = "(whole document)"


class IndexIncompatible(ValueError):
    """The saved index does not belong to this dataset, these passages or this embedding model."""


def unit_passages(index: SectionIndex, unit: Unit) -> list[Passage]:
    if unit == "section":
        return list(index.passages)
    out = []
    for doc in sorted(index.knowledge.documents.values(), key=lambda d: d.id):
        text = "\n".join(f"{label}: {body}" for label, body in doc.sections)
        out.append(Passage(doc.id, DOCUMENT_SECTION, text, ()))
    return out


def embed_text(index: SectionIndex, passage: Passage) -> str:
    """What is embedded for a passage: the document title, then the text (the same content BM25 indexes)."""
    return f"{index.knowledge.documents[passage.doc].title}\n{passage.text}"


def _fingerprint(artifact: dict[str, Any]) -> str:
    body = {k: v for k, v in artifact.items() if k != "index_fingerprint"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def artifact_path(model: str, unit: Unit, dataset_fingerprint: str) -> Path:
    safe = model.replace(":", "-").replace("/", "-")
    return INDEX_DIR / f"{safe}_{unit}_{dataset_fingerprint[:12]}.json"


def build(index: SectionIndex, embedder: Embedder, unit: Unit = "section") -> dict[str, Any]:
    passages = unit_passages(index, unit)
    vectors = embedder.embed([embed_text(index, p) for p in passages], "document")
    artifact: dict[str, Any] = {
        "format": FORMAT,
        "embedder": embedder.identity.as_dict(),
        "unit": unit,
        "text": "document title, newline, passage text; prefix search_document:",
        "dataset_fingerprint": index.knowledge.fingerprint,
        "passages_fingerprint": passages_fingerprint(index),
        "entries": [{"doc": p.doc, "section": p.section, "fingerprint": p.fingerprint,
                     "vector": [round(x, DECIMALS) for x in v]} for p, v in zip(passages, vectors)],
    }
    artifact["index_fingerprint"] = _fingerprint(artifact)
    return artifact


def validate(artifact: dict[str, Any], index: SectionIndex, model: str | None = None,
             digest: str | None = None) -> None:
    """Raise IndexIncompatible unless the artifact matches this dataset, these passages and this model."""
    if artifact.get("format") != FORMAT:
        raise IndexIncompatible(f"unknown index format {artifact.get('format')!r}")
    if artifact.get("index_fingerprint") != _fingerprint(artifact):
        raise IndexIncompatible("index fingerprint does not match its contents (edited or truncated)")
    if artifact["dataset_fingerprint"] != index.knowledge.fingerprint:
        raise IndexIncompatible("index was built for another dataset version")
    unit = artifact.get("unit")
    if unit not in ("section", "document"):
        raise IndexIncompatible(f"unknown unit {unit!r}")
    expected = [(p.doc, p.section, p.fingerprint) for p in unit_passages(index, unit)]
    found = [(e["doc"], e["section"], e["fingerprint"]) for e in artifact["entries"]]
    if found != expected:
        raise IndexIncompatible("index passages differ from the verified dataset's passages")
    dims = artifact["embedder"]["dimensions"]
    if any(len(e["vector"]) != dims for e in artifact["entries"]):
        raise IndexIncompatible("a stored vector has the wrong number of dimensions")
    if model is not None and artifact["embedder"]["model"] != model:
        raise IndexIncompatible(f"index was built with {artifact['embedder']['model']}, not {model}")
    if digest is not None and artifact["embedder"]["digest"] != digest:
        raise IndexIncompatible("index was built with a different build of the embedding model (digest differs)")


def load(path: Path, index: SectionIndex) -> dict[str, Any]:
    if not path.exists():
        raise IndexIncompatible(f"no dense index at {path.name}; run: python -m medgraph.retrieval.dense build")
    artifact = json.loads(path.read_text(encoding="utf-8"))
    validate(artifact, index)
    return artifact


class DenseRetriever:
    def __init__(self, index: SectionIndex, embedder: Embedder, artifact: dict[str, Any]) -> None:
        identity = embedder.identity  # raises EmbeddingUnavailable when the model cannot be reached
        validate(artifact, index, identity.model, identity.digest)
        self.index, self.knowledge, self.embedder, self.artifact = index, index.knowledge, embedder, artifact
        self.unit: Unit = artifact["unit"]
        self.name = "dense" if self.unit == "section" else "dense_document"
        passages = {(p.doc, p.section): p for p in unit_passages(index, self.unit)}
        self.entries = [(passages[(e["doc"], e["section"])], normalize(e["vector"])) for e in artifact["entries"]]
        self.fingerprint = artifact["index_fingerprint"]
        self._queries: OrderedDict[str, list[float]] = OrderedDict()

    def describe(self) -> dict[str, Any]:
        return {"method": self.name, "unit": self.unit, "embedder": self.artifact["embedder"],
                "similarity": "cosine (dot product of L2-normalised vectors)", "passages": len(self.entries),
                "passages_fingerprint": self.artifact["passages_fingerprint"], "index_fingerprint": self.fingerprint,
                "query_cache": QUERY_CACHE}

    def query_vector(self, text: str) -> list[float]:
        text = text.strip()
        if not text:
            raise ValueError("empty query")
        if text in self._queries:
            self._queries.move_to_end(text)
            return self._queries[text]
        vector = self.embedder.embed([text], "query")[0]
        self._queries[text] = vector
        if len(self._queries) > QUERY_CACHE:
            self._queries.popitem(last=False)
        return vector

    def candidates(self, query: Query, docs: set[str]) -> list[Candidate]:
        q = self.query_vector(query.text)
        return [Candidate(p, dot(q, v), (Provenance("dense", "cosine similarity"),))
                for p, v in self.entries if p.doc in docs]

    def retrieve(self, query: Query, scope: Scope = Scope(), limit: int = 20) -> RetrievalRun:
        docs, excluded = in_scope(self.knowledge, scope)
        results = rank(self.candidates(query, docs), self.knowledge, self.name, limit)
        return RetrievalRun(self.name, results, excluded, self.knowledge.fingerprint, self.fingerprint,
                            self.describe())


def load_retriever(index: SectionIndex, embedder: Embedder, unit: Unit = "section") -> DenseRetriever:
    identity = embedder.identity
    path = artifact_path(identity.model, unit, index.knowledge.fingerprint or "")
    return DenseRetriever(index, embedder, load(path, index))


def main() -> None:
    from medgraph.retrieval.embeddings import DEFAULT_MODEL, OllamaEmbedder
    from medgraph.understanding.retrieval import section_index

    index = section_index()
    command = sys.argv[1] if len(sys.argv) > 1 else "check"
    if command == "build":
        embedder = OllamaEmbedder()
        for unit in ("section", "document"):
            artifact = build(index, embedder, unit)
            path = artifact_path(embedder.identity.model, unit, index.knowledge.fingerprint or "")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(artifact, separators=(",", ":")) + "\n", encoding="utf-8")
            print(f"{path.relative_to(REPO)}: {len(artifact['entries'])} vectors, "
                  f"{artifact['embedder']['dimensions']} dimensions, index {artifact['index_fingerprint'][:12]}")
    elif command == "check":
        model = DEFAULT_MODEL
        for unit in ("section", "document"):
            path = artifact_path(model, unit, index.knowledge.fingerprint or "")
            artifact = load(path, index)
            print(f"{path.relative_to(REPO)}: ok ({len(artifact['entries'])} vectors, "
                  f"digest {artifact['embedder']['digest'][:12]})")
    else:
        raise SystemExit("usage: python -m medgraph.retrieval.dense [build|check]")


if __name__ == "__main__":
    try:
        main()
    except (EmbeddingUnavailable, IndexIncompatible) as exc:
        raise SystemExit(f"error: {exc}")
