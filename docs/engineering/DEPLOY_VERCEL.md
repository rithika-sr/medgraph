# Deploying the web demo to Vercel

The hosted demo is the `web/` app in **static mode**. It reads a built-in JSON
snapshot of the synthetic data (`web/public/snapshot/`), so it needs no backend,
no Snowflake and no credentials. The explorer, entity pages, search and the
reasoning view all work. The agent needs a local model, so the hosted Agent
page says so and shows ten recorded example runs, each labelled as a
recording and as a fixed graph route or model-assisted.

## Import settings

In Vercel: **Add New… → Project → Import** `rithika-sr/medgraph`, then set:

| Setting | Value |
|---|---|
| Root Directory | **`web`** (click "Edit" next to it; this is the one that matters) |
| Framework Preset | Next.js (auto-detected once the root is `web`) |
| Build Command | default (`next build`) |
| Output Directory | default |
| Install Command | default (`npm install`) |
| Environment variables | none required (see below) |

No `vercel.json` is needed.

## Data mode

`web/next.config.ts` picks the data source at build time:

- `NEXT_PUBLIC_DATA_MODE`, if set, wins (`static` or `live`).
- Otherwise a Vercel build (Vercel sets `VERCEL=1`) is **static**, and every
  other build, including local `npm run dev`, is **live**.

So the Vercel build is static without any setting. To make that explicit, or
to guard against a future config change, add `NEXT_PUBLIC_DATA_MODE` = `static`
under Project → Settings → Environment Variables (all environments) and
redeploy. Do **not** set `NEXT_PUBLIC_API_BASE_URL` on Vercel: it is unused in
static mode, and there is no public backend.

## Checking the deployment

- The footer reads **"Static snapshot"**, not "API connected".
- `/explore`, `/entities/Part`, `/entity/ProductSystem/SYS-005` (with
  "Show all proofs") and `/search?q=pump` load.
- `/agent` shows the "live agent is not running" notice, and each example chip
  shows a run labelled "Recorded example run · not a live call".

## Updating the snapshot

The snapshot is committed, because Vercel only builds `web/` and cannot run
Python. Regenerate it after any change to the data generator or the API:

```bash
cd backend && uv run python -m medgraph.snapshot
```

It loads the seed-42 data into an in-memory SQLite copy of the Snowflake schema
and calls the real API routes, so no credentials are involved. The backend test
`tests/test_snapshot.py` fails if the committed files are stale.

To re-record the agent examples (needs the local API and Ollama running):

```bash
cd backend && uv run python -m medgraph.snapshot --agent-examples
```

## Previewing static mode locally

With the backend stopped:

```bash
cd web && NEXT_PUBLIC_DATA_MODE=static npm run build && npm start
```

Afterwards, run a plain `npm run build` (or `npm run dev`) to get back to live
mode. The mode is fixed at build time.
