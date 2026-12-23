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
| `GET /entities/{class_name}` | Snowflake | List entities of a class |
| `GET /entities/{class_name}/{entity_id}` | Snowflake | One entity with its relationships |
| `GET /search` | Snowflake | Substring search over names and titles |
| `GET /reason/{class_name}/{entity_id}` | in-memory graph | Asserted and inferred facts with proofs |
| `POST /agent` | LLM, Snowflake, graph | Ask the grounded agent |

### `GET /health`

Touches neither Snowflake nor the LLM.

```json
{"status": "ok"}
```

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

Response shape, abridged from a recorded run:

```json
{
  "answer": "Part PART-0004 depends on Part PART-0005 and Part PART-0001.",
  "trace": [
    {
      "tool": "get_relationship",
      "args": {"class_name": "Part", "entity_id": "PART-0004", "predicate": "med:dependsOn", "direction": "outgoing"},
      "result": {"found": true, "outgoing": [
        {"fact": "id:Part/PART-0004 med:dependsOn id:Part/PART-0005", "source": "asserted"},
        {"fact": "id:Part/PART-0004 med:dependsOn id:Part/PART-0001", "source": "inferred", "rule": "R1"}
      ]}
    }
  ],
  "grounded": true,
  "steps": 2
}
```

The model's wording can differ between runs. `grounded` is `false` when the
answer was withheld because it named an ID that no tool returned.

## Errors

| Status | When | Example `detail` |
| --- | --- | --- |
| 400 | Unknown class | `Unknown class 'Gadget'. Expected one of: Department, ...` |
| 404 | Entity not found | `Part PART-9999 not found` |
| 422 | Validation failed (ID pattern, limits, extra body fields) | FastAPI's list of validation errors |
| 503 | The LLM is unreachable or returned an error | `agent unavailable: cannot reach the LLM at ...` |
| 504 | The agent took longer than 60 seconds | `agent timed out after 60s (...)` |

Entity and search routes return a 500 if Snowflake is not configured or not
reachable; `/health` and `/reason` do not need it.
