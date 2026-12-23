# API reference

The FastAPI service in `backend/src/medgraph/api/app.py`. It is read-only and
intended for local use: there is no authentication, and CORS allows
`http://localhost:3000` with methods GET and POST.

Start it from `backend/`:

```bash
uv run uvicorn medgraph.api.app:app --port 8000
```

FastAPI also serves its generated OpenAPI schema at `/openapi.json` and
interactive docs at `/docs`.

The examples below are real responses from the seed-42 data.

## Classes and IDs

`class_name` is one of the nine ontology classes backed by a table:
`Department`, `HospitalSite`, `FieldServiceEngineer`, `ProductSystem`, `Part`,
`ServiceProcedure`, `KnowledgeArticle`, `Incident`, `WorkOrder`.

`entity_id` must match `^[A-Z]+-[0-9]+$` and be at most 32 characters, for
example `PART-0004` or `SYS-005`.

## Routes

| Method and path | Reads | Purpose |
| --- | --- | --- |
| `GET /health` | nothing | Liveness |
| `GET /ready` | last source verification | Readiness and the dataset identity being served |
| `GET /entities/{class_name}` | source | List entities of a class |
| `GET /entities/{class_name}/{entity_id}` | source | One entity with its relationships |
| `GET /search` | source | Substring search over names and titles |
| `GET /reason/{class_name}/{entity_id}` | verified graph | Asserted and inferred facts with proofs |
| `POST /agent` | LLM, source, graph | Ask the agent; answers are verified claim by claim |

"Source" is the one data source `MEDGRAPH_SOURCE` selects: `snowflake`
(default) or `offline`. The last four routes answer 503 unless the source was
verified as the expected dataset; see `GET /ready`.

### `GET /health`

Liveness only. Touches neither the data source nor the LLM. Unchanged since
version 0.1.0.

```json
{"status": "ok"}
```

### `GET /ready`

200 when the source matches the expected manifest, 503 otherwise. Both carry
the same body. It holds no host, account, user, role or connection details,
and a read failure is reported by exception type only.

```json
{
  "status": "ready",
  "mode": "offline",
  "checked_at": "2026-12-23T10:00:00+00:00",
  "source_available": true,
  "dataset": {"id": "medgraph-synthetic-field-service", "version": "v1", "seed": 42,
              "fingerprint": "44b905ca...", "graph_fingerprint": "0809864c...",
              "ontology_fingerprint": "fad3bfec...", "reasoner_profile": "medgraph-reasoner/1: ..."},
  "found": {"fingerprint": "44b905ca...", "known_as": null},
  "graph": {"ready": true, "asserted": 854, "inferred": 800, "fingerprint": "0809864c..."},
  "validation": {"status": "passed", "scope": "expected dataset, checked when the manifest was written"},
  "agent_runtime": {"provider": "openai-compatible", "model": "qwen2.5:7b", "status": "reachable"},
  "reasons": []
}
```

| `status` | Meaning |
| --- | --- |
| `ready` | Every table matches row for row, and the graph built from those rows matches the manifest |
| `mismatch` | The source was read but holds other data (each table's missing, unexpected and changed rows are counted in `reasons`), or the ontology or reasoner changed since the manifest was written |
| `unavailable` | The source could not be read |
| `unverified` | No expected manifest, an unreadable one, or an invalid `MEDGRAPH_SOURCE` |

A ready result is kept until the API restarts. Any other result is checked
again at most every 30 seconds, on the next request. The full per-table
report is printed by `uv run python -m medgraph.reconcile`.

### `GET /entities/{class_name}?limit=50`

`limit` is 1 to 500, default 50.

```bash
curl "http://localhost:8000/entities/Part?limit=2"
```

```json
[
  {"id": "PART-0001", "class": "Part", "label": "Detector array"},
  {"id": "PART-0002", "class": "Part", "label": "Tube cooling pump"}
]
```

### `GET /entities/{class_name}/{entity_id}`

The row's columns plus relationships in both directions, from the
`ONTOLOGY.ENTITY_RELATIONSHIPS` table and the foreign-key columns.

```bash
curl "http://localhost:8000/entities/Part/PART-0004"
```

```json
{
  "entity": {
    "id": "PART-0004", "class": "Part", "part_id": "PART-0004",
    "name": "Collimator assembly", "criticality": "medium",
    "part_of_system_id": "SYS-001"
  },
  "relationships": [
    {"direction": "outgoing", "predicate": "med:partOf", "class": "ProductSystem", "id": "SYS-001"},
    {"direction": "incoming", "predicate": "med:dependsOn", "class": "Part", "id": "PART-0002"},
    {"direction": "outgoing", "predicate": "med:dependsOn", "class": "Part", "id": "PART-0005"},
    {"direction": "incoming", "predicate": "med:dependsOn", "class": "Part", "id": "PART-0006"},
    {"direction": "incoming", "predicate": "med:documents", "class": "KnowledgeArticle", "id": "KA-006"},
    {"direction": "incoming", "predicate": "med:documents", "class": "KnowledgeArticle", "id": "KA-025"}
  ]
}
```

### `GET /search?q=...&limit=25`

`q` is 1 to 100 characters, matched case-insensitively as a substring. `limit`
is 1 to 500, default 25. The value is passed as a bound parameter, with `%`,
`_` and `!` escaped.

```bash
curl "http://localhost:8000/search?q=bearing&limit=3"
```

```json
[
  {"id": "KA-004", "class": "KnowledgeArticle", "label": "Field fix for gantry bearing (CT Scanner Model CX-64)"},
  {"id": "KA-023", "class": "KnowledgeArticle", "label": "Preventive maintenance for gantry bearing (CT Scanner Model CX-64)"},
  {"id": "PART-0005", "class": "Part", "label": "Gantry bearing"}
]
```

### `GET /reason/{class_name}/{entity_id}`

Facts where the entity is the subject or the object. Terms are compact IRIs:
`med:` for the ontology, `id:` for instances.

```bash
curl "http://localhost:8000/reason/Part/PART-0004"
```

Abridged (8 asserted and 4 inferred facts in full):

```json
{
  "entity": "id:Part/PART-0004",
  "asserted": [
    {"s": "id:Part/PART-0004", "p": "med:dependsOn", "o": "id:Part/PART-0005"},
    {"s": "id:Part/PART-0004", "p": "med:partOf", "o": "id:ProductSystem/SYS-001"}
  ],
  "inferred": [
    {
      "triple": {"s": "id:Part/PART-0004", "p": "med:dependsOn", "o": "id:Part/PART-0001"},
      "rule": "R1",
      "from": [
        {"s": "id:Part/PART-0004", "p": "med:dependsOn", "o": "id:Part/PART-0005"},
        {"s": "id:Part/PART-0005", "p": "med:dependsOn", "o": "id:Part/PART-0001"}
      ],
      "axioms": [
        {"s": "med:dependsOn", "p": "rdf:type", "o": "owl:TransitiveProperty"}
      ]
    }
  ]
}
```

### `POST /agent`

Body: exactly one field, `question`, 1 to 500 characters.

```bash
curl -X POST http://localhost:8000/agent \
  -H "Content-Type: application/json" \
  -d '{"question": "What does PART-0004 depend on?"}'
```

Response shape (`agent-response/3`, Mission 05A), abridged from a real
response to the question above:

```json
{
  "response_status": "answered",
  "answer": "The complete list: Collimator assembly (PART-0004) depends on Gantry bearing (PART-0005), Detector array (PART-0001). Collimator assembly (PART-0004) depends on Detector array (PART-0001). Inferred by rule R1, transitive from: PART-0004 med:dependsOn PART-0005; PART-0005 med:dependsOn PART-0001.",
  "claims": [
    {
      "claim": {"claim_id": "C1", "claim_type": "collection", "subject": "PART-0004",
                "predicate": "med:dependsOn", "object": ["PART-0005", "PART-0001"], "basis": "any",
                "direction": "outgoing", "scope": "complete", "evidence_refs": ["E1"], "...": "..."},
      "status": "supported",
      "reason": "exactly the 2 outgoing med:dependsOn items of PART-0004",
      "evidence_used": ["E1"],
      "evidence_provenance": "cited",
      "world": "closed",
      "proof": null,
      "rendered": "The complete list: Collimator assembly (PART-0004) depends on Gantry bearing (PART-0005), Detector array (PART-0001).",
      "citation_repair": null
    }
  ],
  "citations": ["..."],
  "verification_summary": {"proposed": 2, "supported": 2, "withheld": 0,
                           "by_status": {"supported": 2}, "verifier": "claim-verifier/1"},
  "limitations": [
    "Checked against tool results from this request and dataset v1 (44b905ca8735) by claim-verifier/1.",
    "Document content is checked as exact quotation only; paraphrase is not verified."
  ],
  "dataset_identity": {"id": "medgraph-synthetic-field-service", "version": "v1", "fingerprint": "44b905ca...", "...": "..."},
  "trace": [
    {"tool": "get_relationship", "tool_call_id": "route-1", "origin": "route", "evidence_ids": ["E1", "E2", "E3"],
     "args": {"class_name": "Part", "entity_id": "PART-0004", "predicate": "med:dependsOn", "direction": "outgoing"},
     "result": {"found": true, "outgoing": ["..."]}}
  ],
  "steps": 0,
  "grounded": true,
  "route": {"name": "relationship", "kind": "deterministic", "reason": "one relationship in one direction"},
  "question": {"version": "question-spec/1", "text": "What does PART-0004 depend on?",
               "requested": {"intent": "relationship", "shape": "list", "predicate": "med:dependsOn",
                             "direction": "outgoing", "...": "..."},
               "references": [{"text": "PART-0004", "kind": "id", "status": "resolved", "entity_id": "PART-0004",
                               "method": "exact_id", "candidates": [], "...": "..."}],
               "ambiguities": []},
  "relevance": {"version": "relevance/1", "status": "relevant",
                "claims": {"C1": {"category": "core", "reason": "the relationship and direction asked"}, "...": "..."},
                "off_question": [], "scope": "structural: entities, predicates, directions, classes and sections only"},
  "completeness": {"status": "complete", "asked": ["outgoing med:dependsOn of PART-0004"], "missing": []},
  "execution": {"total_ms": 66.6, "model_calls": 0, "tool_calls": 1, "cached_tool_calls": 0,
                "source_queries": 10, "deadline_s": 55.0, "deadline_reached": false, "...": "..."}
}
```

- `answer` is rendered by templates from the `supported` claims only. Other
  claims are listed in `claims` with their status and reason and are never
  part of `answer`. Supported claims that the relevance check marks
  `off_question` stay in `claims` and are left out of `answer`.
- `route.kind` is `deterministic` (answered by a fixed route, no model call)
  or `model` (the model-assisted loop). Both go through the same verifier
  and renderer. `steps` counts model calls, so it is 0 on a deterministic
  route.
- `question` is the QuestionSpec: what the wording asks and how each
  reference resolved (`resolved`, `ambiguous`, `unresolved`, `not_found`).
  The model never writes it.
- `relevance.status`: relevant, partially_relevant, not_relevant,
  not_checked. Structural only; see
  [CLAIM_VERIFICATION.md](../architecture/CLAIM_VERIFICATION.md).
- `completeness.status`: complete, partial, not_started (clarification),
  none; `missing` names what was asked and not answered, `unavailable` what
  the dataset does not have.
- `execution` holds timings, model and tool call counts, source queries and
  whether the 55 s request deadline was reached. On a timeout the API still
  returns 504 after 60 s; the worker thread is not cancelled (F-08).
- `response_status`: answered, partially_answered, not_found,
  insufficient_evidence, clarification_needed, out_of_scope,
  verification_failed.
- `grounded` keeps its earlier meaning: every entity ID in `answer` came from
  a tool result. It is not a verification result.
- The model's own draft is not returned.
- Since Mission 05, `question.requested.intent` can be `compose`: a typed
  graph query (`question.requested.query`, `graph-query/1`) with one of
  three operations: `traverse` (two hops), `compare_relations` (the same
  relationship for two entities) or `compare_attribute` (one attribute for
  two entities). The routes are named after the operation. A comparison of
  an attribute the ontology types as plain text, such as part criticality or
  incident severity, returns both values and a limitation saying the dataset
  defines no order for it. The status is then `partially_answered`.
- A `search_knowledge` result in `trace` lists documents with their best
  sections, `matched_terms` (stemmed) and `score`, plus a `graph` list of
  ranking reasons (`entity_association`, `document_lineage` or
  `class_context`, with a detail and a path). The response also carries
  `ranking` (`method`, and the evaluation it comes from) and a `note` that
  scores and graph reasons only order documents. A document reached only
  through the graph has score 0 and no matched terms. See
  [ADR 0009](../adr/0009-graph-enhanced-lexical-retrieval.md).

The web client refuses a response without `route`, `relevance`,
`completeness` and `execution` with a message that the backend may be older
than the page, instead of showing it.

The model's choices can differ between runs; deterministic routes give the
same answer for the same question and dataset.

## Errors

| Status | When | Example `detail` |
| --- | --- | --- |
| 400 | Unknown class | `Unknown class 'Gadget'. Expected one of: Department, ...` |
| 404 | Entity not found | `Part PART-9999 not found` |
| 422 | Validation failed (ID pattern, limits, extra body fields) | FastAPI's list of validation errors |
| 503 | The source is not verified (any knowledge route) | `knowledge service not ready: source mismatch. See GET /ready.` |
| 503 | The LLM is unreachable or returned an error | `agent unavailable: cannot reach the LLM at ...` |
| 504 | The agent took longer than 60 seconds | `agent timed out after 60s (...)` |

If the source cannot be read at startup, knowledge routes answer 503. If it
was verified and later becomes unreachable, entity and search routes return a
500 for that request; `/health`, `/ready` and `/reason` keep answering.
