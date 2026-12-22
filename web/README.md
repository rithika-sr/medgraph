# MedGraph web

Lean Next.js (App Router, TypeScript, Tailwind) frontend for the read-only
MedGraph FastAPI backend. This step is setup only: an API client and a
health-check page.

```bash
cp .env.example .env.local   # NEXT_PUBLIC_API_BASE_URL, default http://localhost:8000
npm install
npm run dev                  # http://localhost:3000 (the backend's allowed CORS origin)
```

The backend must be running on :8000 (from `backend/`):
`uv run uvicorn medgraph.api.app:app --port 8000`.
