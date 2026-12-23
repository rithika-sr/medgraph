"""Comparable retrievers over the canonical article and procedure sections (Mission 05).

Every retriever here reads the same passages: the labelled sections of the
documents in the verified rows (``understanding.knowledge.KnowledgeIndex``),
each with its document title. They differ only in how they rank them:

- ``lexical``: BM25, the Mission 05A index, unchanged;
- ``dense``: cosine similarity of local embeddings (``embeddings.Embedder``);
- ``fusion``: reciprocal rank fusion of two ranked lists;
- ``graph``: a base retriever plus bounded graph mechanisms (entity scope,
  version policy, dependency expansion), each recorded as provenance.

A rank or a score is never evidence that a passage answers a question: what a
passage says reaches an answer only as an exact quotation the verifier checks.
"""
