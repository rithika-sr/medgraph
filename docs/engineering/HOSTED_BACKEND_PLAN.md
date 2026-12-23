# Hosted backend plan

> **Status: plan only.** The static web demo is deployed (see
> [DEPLOY_VERCEL.md](DEPLOY_VERCEL.md)); the API, Snowflake access and model
> are not hosted anywhere. The container image in `backend/Dockerfile` has not
> been built or run. The compose file does not set `read_only: true`, because
> the Snowflake connector may write caches under `$HOME`; verify that before
> adding it. This document lists what must change before the live backend
> runs anywhere other than a laptop.

## What runs where today

| Piece     | Local setup                                   | Hosted target                                   |
| --------- | --------------------------------------------- | ----------------------------------------------- |
| API       | `uvicorn` on :8000, or `docker compose up`    | One container from `backend/Dockerfile`         |
| Snowflake | Personal user + password from `backend/.env`  | Dedicated service user with key-pair auth       |
| LLM       | Ollama on the host (`qwen2.5:7b`)             | Hosted OpenAI-compatible endpoint (config only) |
| Web       | `npm run dev` on :3000                        | Static/edge host for the Next.js build          |

## 1. Snowflake: service user with key-pair authentication

Today the API connects with a personal user and password, then switches to the
`MEDGRAPH_READER` role. A hosted API should use a dedicated identity that can do
nothing else.

1. **Generate a key pair** offline, outside the repository. Store the private
   key only in the host's secret manager, never in git or in the image.
2. **Create a service user**, for example `MEDGRAPH_API_SVC`:
   - `TYPE = SERVICE`, so password and MFA login are impossible;
   - `DEFAULT_ROLE = MEDGRAPH_READER`;
   - `DEFAULT_WAREHOUSE = MEDGRAPH_WH`;
   - `DEFAULT_SECONDARY_ROLES = ()`;
   - `RSA_PUBLIC_KEY` set to the public key;
   - grant it `MEDGRAPH_READER` **only**.

   This can be a new idempotent script, `004_api_service_user.sql`, in the same
   style as 001–003.
3. **Add a network policy** that restricts the user to the hosting provider's
   egress IPs.
4. **Code change, small and isolated:** `snowflake_client.connect()` should
   accept `private_key_file` (or key bytes from an env var) as an alternative to
   `password`, chosen by which setting is present. Keep the API's
   `USE SECONDARY ROLES NONE` call: it is defence in depth even with the user
   default set.
5. **Rotation:** Snowflake allows two public keys per user (`RSA_PUBLIC_KEY`
   and `RSA_PUBLIC_KEY_2`), so keys can be rotated without downtime.

The setup and loading scripts (001–003 and the loader) stay operator-only and
keep using an admin identity locally. They never run from the hosted API.

## 2. Agent: swap Ollama for a hosted model

The agent already talks to any OpenAI-compatible endpoint, so this is
configuration:

```text
LLM_BASE_URL=<provider's OpenAI-compatible base URL>
LLM_MODEL=<model id>
LLM_API_KEY=<from the secret manager>
```

Before switching, re-run the live agent tests against the new model
(`MEDGRAPH_LLM_IT=1 uv run pytest -q tests/test_agent.py tests/test_agent_api.py`).
They encode the relationship-direction and grounding behaviour that broke on
smaller models.

A hosted model costs money per request. Before exposing `POST /agent`, add:

- per-client rate limiting and a request budget;
- a provider-side spend cap;
- authentication (see section 3).

Re-check `AGENT_TIMEOUT_S` (60 s) and the client timeout (120 s) against the
provider's latency.

## 3. API hardening

- **CORS:** add the deployed web origin to `allow_origins`. It is hard-coded to
  `http://localhost:3000` today; read it from configuration.
- **Authentication:** the API has none. At minimum, put it behind the host's
  auth proxy or an API key. Require it for `POST /agent`, which costs money once
  the model is hosted.
- **Container hardening to verify before enabling:**
  - a read-only root filesystem with a writable `/tmp` and `$HOME/.cache`. The
    Snowflake connector writes caches, so this was left out of
    `docker-compose.yml` because it could not be tested;
  - dropping all Linux capabilities.
- **Reasoning graph:** it is built in memory at first request from the seeded
  generator. Warm it at startup (call
  `knowledge_graph()`) so the first user request is not slow.

## 4. Web

- Set `NEXT_PUBLIC_API_BASE_URL` to the API's public URL at build time. It is
  inlined into the browser bundle, so it must not contain secrets.
- Deploy the production build (`npm run build`) to a static/edge host, or
  containerize it with a second Dockerfile if one platform should host both.

## 5. Cost guardrails (already in place, keep them)

- `MEDGRAPH_WH` is an X-Small `STANDARD` warehouse with `AUTO_SUSPEND = 60`.
- The `MEDGRAPH_MONITOR` resource monitor sets a 10-credit monthly quota and
  suspends the warehouse at 100%.
- Hosted traffic keeps the warehouse awake more often. Watch credit usage in
  the first week and lower the quota if needed.

## Checklist before a first deploy

- [ ] `004_api_service_user.sql` written, reviewed, and run.
- [ ] Key-pair support added to `connect()`, with offline tests.
- [ ] Private key and LLM key are in the host's secret manager, not in env files.
- [ ] Image built and run locally (`docker compose up --build`); `/health` and
      one `/entities` call work.
- [ ] CORS origin and API authentication configured.
- [ ] Rate limit and spend cap in front of `POST /agent`.
- [ ] Live agent tests pass against the hosted model.
