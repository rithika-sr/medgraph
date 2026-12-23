# MedGraph web

The Next.js 16 (App Router, React 19, Tailwind CSS 4) frontend for MedGraph.

```bash
cp .env.example .env.local
npm install
npm run dev
```

Open <http://localhost:3000>. In live mode (the default locally) it needs the
API on port 8000. To run without a backend, build in static mode:

```bash
NEXT_PUBLIC_DATA_MODE=static npm run build && npm start
```

See the [developer guide](../docs/DEVELOPER_GUIDE.md#13-frontend) for routes,
data modes and the snapshot.
