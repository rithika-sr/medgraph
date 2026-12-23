# Screenshot capture guide

The images in `docs/screenshots/` are produced by
`scripts/capture-screenshots.mjs`. The script drives a local headless Chrome
over the DevTools protocol and needs no npm dependencies. Every desktop shot
uses the same viewport, so the set looks consistent.

| File | Page | Viewport |
| --- | --- | --- |
| `landing.jpg` | `/`, demo stopped on the inference stage | 1440 × 1000, DPR 2 |
| `entity-graph.jpg` | `/entity/ProductSystem/SYS-005`, relationship graph | 1440 × 1000, DPR 2 |
| `entity-record.jpg` | `/entity/Part/PART-0004`, header and attributes | 1440 × 1000, DPR 2 |
| `reasoning-proof.jpg` | `/entity/Part/PART-0004`, first proof expanded | 1440 × 1000, DPR 2 |
| `agent-part-0004.jpg` | `/agent`, "What does PART-0004 depend on?" | 1440 × 1000, DPR 2 |
| `agent-sys-999.jpg` | `/agent`, "Tell me about SYS-999" | 1440 × 1000, DPR 2 |
| `how-it-works.jpg` | `/about` | 1440 × 1000, DPR 2 |
| `mobile-demo.jpg` | `/`, the demo on a phone | 390 × 844, DPR 3 |

## Prerequisites

The agent shots need the live stack: the API on port 8000, Snowflake
credentials in `backend/.env`, and Ollama serving `qwen2.5:7b` with
`OLLAMA_CONTEXT_LENGTH=8192`. The other shots work against either the live
build or a static build.

Use the production build, not the dev server, so no Next.js dev overlay is
captured:

```bash
cd backend && uv run uvicorn medgraph.api.app:app --port 8000
```

```bash
cd web && npm run build && npm start
```

## Capture

From the repository root:

```bash
node scripts/capture-screenshots.mjs
```

Pass shot names to retake only some of them, for example
`node scripts/capture-screenshots.mjs landing mobile-demo`.

Environment variables:

- `BASE_URL`: the site to capture (default `http://localhost:3000`).
- `CHROME_PATH`: the Chrome binary (default is the macOS install path).
- `OUT_DIR`: where to write images (default `docs/screenshots`).

The script waits for fonts and for a page-specific ready condition, writes a
PNG, and converts it to JPEG (quality 82) with `sips`, which ships with macOS.
On another OS, replace that step with any PNG to JPEG converter.

## Check before committing

Open every image. Agent shots depend on a live model, so confirm the answer
is grounded and the trace is visible. Confirm nothing is mid-animation and
that no image shows credentials, local paths, or account names.
