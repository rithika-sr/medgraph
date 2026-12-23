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

Response shape (`agent-response/2`), abridged from a recorded run:

```json
{
  "response_status": "answered",
  "answer": "Collimator assembly (PART-0004) depends on Gantry bearing (PART-0005). Collimator assembly (PART-0004) depends on Detector array (PART-0001). Inferred by rule R1, transitive from: PART-0004 med:dependsOn PART-0005; PART-0005 med:dependsOn PART-0001.",
  "claims": [
    {
      "claim": {"claim_id": "C2", "claim_type": "relationship", "subject": "PART-0004",
                "predicate": "med:dependsOn", "object": "PART-0001", "basis": "inferred",
                "direction": "outgoing", "evidence_refs": ["E3"], "...": "..."},
      "status": "supported",
      "reason": "inferred, re-derived under R1 from asserted premises",
      "evidence_used": ["E3"],
      "evidence_provenance": "cited",
      "world": "closed",
      "proof": {"rule": "R1",
                "premises": [["PART-0004", "med:dependsOn", "PART-0005"], ["PART-0005", "med:dependsOn", "PART-0001"]],
                "axioms": [["med:dependsOn", "rdf:type", "owl:TransitiveProperty"]]},
      "rendered": "Collimator assembly (PART-0004) depends on Detector array (PART-0001). Inferred by rule R1, ..."
    }
  ],
  "citations": [
    {"evidence_id": "E3", "evidence_type": "fact", "source_entity": "PART-0004",
     "summary": "PART-0004 med:dependsOn PART-0001 (inferred by R1)",
     "tool": "get_relationship", "tool_call_id": "call-1", "location": "result.outgoing[1]"}
  ],
  "verification_summary": {"proposed": 2, "supported": 2, "withheld": 0,
                           "by_status": {"supported": 2}, "verifier": "claim-verifier/1"},
  "limitations": [
    "Checked against tool results from this request and dataset v1 (44b905ca8735) by claim-verifier/1.",
    "Document content is checked as exact quotation only; paraphrase is not verified."
  ],
  "dataset_identity": {"id": "medgraph-synthetic-field-service", "version": "v1", "fingerprint": "44b905ca...", "...": "..."},
  "trace": [
    {"tool": "get_relationship", "tool_call_id": "call-1", "evidence_ids": ["E1", "E2", "E3", "..."],
     "args": {"class_name": "Part", "entity_id": "PART-0004", "predicate": "med:dependsOn", "direction": "outgoing"},
     "result": {"found": true, "outgoing": ["..."]}}
  ],
  "steps": 2,
  "grounded": true
}
```

- `answer` is rendered by templates from the `supported` claims only. Other
  claims are listed in `claims` with their status and reason and are never
  part of `answer`.
- `response_status`: answered, partially_answered, not_found,
  insufficient_evidence, clarification_needed, out_of_scope,
  verification_failed. Claim statuses and policies are in
  [CLAIM_VERIFICATION.md](../architecture/CLAIM_VERIFICATION.md).
- `grounded` keeps its earlier meaning: every entity ID in `answer` came from
  a tool result. It is not a verification result.
- The model's own draft is not returned.

The model's choices can differ between runs.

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
