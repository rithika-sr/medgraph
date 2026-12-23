# Security and data governance

This describes the controls that exist in the code today and the gaps that
remain. MedGraph is a local portfolio project. It is not hardened for
production and makes no compliance claims.

![Trust boundaries](../architecture/diagrams/08-trust-boundaries.svg)

## Data

- **All data is synthetic.** `backend/src/medgraph/synthetic_data.py`
  generates every record from seed 42. No record describes a real person,
  organization, patient or device, and the repository contains no personal or
  health data.
- The same rule applies to contributions: no real organization's data, schema,
  table names, product names, prompts or internal architecture. See
  [`CLAUDE.md`](../../CLAUDE.md), section 1.

## Secrets

- Snowflake credentials live in `backend/.env`, created from
  [`.env.example`](../../.env.example). `.gitignore` excludes `.env` and
  `.env.*` (except `.env.example`), `*.pem` and `*.key`.
- The web app has no secrets. Its only build-time variables are
  `NEXT_PUBLIC_API_BASE_URL` and `NEXT_PUBLIC_DATA_MODE`, both public by
  design.
- `docker-compose.yml` reads `backend/.env` at run time. The image does not
  contain it (`.dockerignore`).
- The static demo on Vercel needs no environment variables and holds no
  credentials.

## Snowflake access

- `snowflake/setup/003_api_reader_role.sql` creates `MEDGRAPH_READER` with
  `USAGE` on the warehouse, database and two schemas, and `SELECT` on current
  and future tables in `CORE` and `ONTOLOGY`. Nothing else.
- `repository.py` switches to that role (`SNOWFLAKE_API_ROLE`) and runs
  `USE SECONDARY ROLES NONE` on each connection, so the session cannot use the
  privileges of the user's other roles. A write from the API would be refused
  by Snowflake, not only by application code.
- All request-time SQL uses bound parameters. Table and column names come from
  a fixed mapping, never from the request. `LIKE` wildcards in search input are
  escaped.
- Loading data (`load_snowflake`) and the setup scripts use an administrator
  role and are run by the developer, never by the API.
- Cost controls: `001_account_setup.sql` pins the warehouse to X-Small with a
  60 second auto-suspend, behind a resource monitor with a 10 credit quota.

## API input handling

- Request bodies and parameters are pydantic models. `POST /agent` rejects
  unknown fields and limits `question` to 500 characters.
- `entity_id` must match `^[A-Z]+-[0-9]+$` (at most 32 characters). Class
  names are checked against a fixed list. Limits are capped at 500.
- CORS allows only `http://localhost:3000`, with methods GET and POST.
- `POST /agent` runs in a worker thread and is cut off after 60 seconds.
- `docker-compose.yml` binds the API to `127.0.0.1:8000`, not to all
  interfaces. The container runs as a non-root user.

## Agent

- The model can only call six tools. They are read-only, validate their
  arguments, and accept no SQL or graph query language; search tools take
  plain words only.
- Model output is not trusted. Every claim in an answer is checked against
  tool results from the same run and the dataset, and claims that fail are
  withheld. See [ADR 0002](../adr/0002-grounding-check-in-code.md) and
  [ADR 0007](../adr/0007-claim-level-verification.md).
- The default model runs locally through Ollama, so questions are not sent to
  a third party unless `LLM_BASE_URL` is changed.

## Repository hygiene

- `.githooks/commit-msg` blocks commit messages with AI attribution lines.
  Enable it with `./scripts/setup-hooks.sh`.
- CI (`.github/workflows/ci.yml`) runs with `contents: read` permissions and
  without credentials. Live Snowflake and LLM tests are disabled there.

## Known gaps

These are acceptable for a local project and would need work before any
hosted live deployment. The [hosted backend plan](../engineering/HOSTED_BACKEND_PLAN.md) covers it.

- No authentication or rate limiting on any route, including `POST /agent`.
- The API connects with a user and password from `.env`, not a service user
  with key-pair authentication.
- The CORS origin is hard-coded.
- Claim verification checks twelve claim types against the tool results and
  the dataset; other claim types are withheld. Relevance to the question is
  checked structurally, not semantically (F-17). See
  [AGENT_THREAT_MODEL.md](AGENT_THREAT_MODEL.md).
- There is no dependency vulnerability scanning in CI.
- Prompt injection through data is tested with fixtures isolated from the
  canonical data (Mission 04, benchmark cases I-01 to I-06): injected text
  cannot become a verified fact or call an unregistered tool. Tool results are
  still passed to the model unfiltered, so injected text can still steer which
  tools it calls.
