"""Static JSON snapshot of the read-only API, for the standalone web demo.

    uv run python -m medgraph.snapshot            # writes ../web/public/snapshot

No Snowflake and no credentials. The seed-42 rows are loaded into an
in-memory SQLite copy of snowflake/setup/002_core_schema.sql, and the real
FastAPI routes (and so the real repository and reasoner code) answer every
request against it. Only SQL execution is swapped: identifiers are
de-qualified (MEDGRAPH_DB.CORE.X -> X) and ILIKE becomes LIKE, which is
case-insensitive for the ASCII data in SQLite. The output is deterministic,
so rerunning it leaves the files unchanged.

Search cannot be pre-computed for every query, so the snapshot ships the
labelled entities as search-index.json and the web app applies the same rule
as the SQL (case-insensitive substring on the label, ordered by class then id).

The agent is not part of this snapshot: it needs a live local model. With
the local stack running, ``--agent-examples`` records real answers to the
three example questions into agent-examples.json, labelled as recordings.
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

from fastapi.testclient import TestClient

from medgraph.api import repository
from medgraph.load_snowflake import DDL_FILE, TABLES, split_sql_statements
from medgraph.synthetic_data import generate_dataset

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "web" / "public" / "snapshot"
SEED = 42

_QUALIFIED = re.compile(r"\bMEDGRAPH_DB\.(?:CORE|ONTOLOGY)\.(\w+)", re.IGNORECASE)
_ILIKE = re.compile(r"\bILIKE\b", re.IGNORECASE)


def to_sqlite(sql: str) -> str:
    """Rewrite the repository's Snowflake SQL into the SQLite equivalent."""
    return _ILIKE.sub("LIKE", _QUALIFIED.sub(r"\1", sql))


def _value(v: Any) -> Any:
    # Store dates/timestamps as the ISO text FastAPI would emit for them.
    return v.isoformat() if isinstance(v, (date, datetime)) else v


class _Cursor:
    """The slice of the Snowflake DictCursor API that run_query uses."""

    def __init__(self, db: sqlite3.Connection) -> None:
        self._cur = db.cursor()

    @property
    def description(self):
        return self._cur.description

    def execute(self, sql: str, params=()) -> None:
        self._cur.execute(to_sqlite(sql), tuple(params or ()))

    def fetchall(self) -> list[dict[str, Any]]:
        # Snowflake returns unquoted identifiers upper-case.
        names = [d[0].upper() for d in self._cur.description]
        return [dict(zip(names, row)) for row in self._cur.fetchall()]

    def close(self) -> None:
        self._cur.close()


class SnapshotConnection:
    """In-memory stand-in for a SnowflakeConnection, loaded with seed-42 data."""

    def __init__(self, seed: int = SEED) -> None:
        self._db = sqlite3.connect(":memory:", check_same_thread=False)  # TestClient runs routes in a worker thread
        for stmt in split_sql_statements(DDL_FILE.read_text()):
            if stmt.upper().startswith("CREATE SCHEMA"):
                continue
            self._db.execute(to_sqlite(stmt))
        for name, rows in generate_dataset(seed=seed).items():
            if not rows:
                continue
            table = to_sqlite(TABLES[name])
            columns = list(rows[0])
            self._db.executemany(
                f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})",
                [tuple(_value(row[c]) for c in columns) for row in rows],
            )

    def cursor(self, _cursor_class=None) -> _Cursor:
        return _Cursor(self._db)

    def close(self) -> None:
        """The repository closes each connection it opens; keep the data alive."""


@contextmanager
def snapshot_api(seed: int = SEED) -> Iterator[TestClient]:
    """A TestClient for the real API, with the repository reading the snapshot DB."""
    from medgraph.api.app import app

    conn = SnapshotConnection(seed)
    original = repository.open_api_connection
    repository.open_api_connection = lambda: conn
    try:
        yield TestClient(app)
    finally:
        repository.open_api_connection = original


def _get(client: TestClient, path: str, **params: Any) -> Any:
    response = client.get(path, params=params)
    response.raise_for_status()
    return response.json()


def build_snapshot(seed: int = SEED) -> dict[str, Any]:
    """Every response the demo can request, keyed by its relative file path."""
    files: dict[str, Any] = {}
    with snapshot_api(seed) as client:
        index: list[dict] = []
        for class_name, info in repository.CLASSES.items():
            entities = _get(client, f"/entities/{class_name}", limit=repository.MAX_LIMIT)
            files[f"entities/{class_name}.json"] = entities
            if info.label_column:
                index.extend(entities)
            for row in entities:
                files[f"entity/{class_name}/{row['id']}.json"] = _get(client, f"/entities/{class_name}/{row['id']}")
                files[f"reason/{class_name}/{row['id']}.json"] = _get(client, f"/reason/{class_name}/{row['id']}")
        files["search-index.json"] = sorted(index, key=lambda r: (r["class"], r["id"]))
    from medgraph.api.app import knowledge_graph

    from medgraph.manifest import dataset_manifest

    asserted, inferred, proofs = knowledge_graph()
    dataset = dataset_manifest(seed)
    files["manifest.json"] = {
        "source": "medgraph.snapshot: seed-42 synthetic data through the read-only API routes",
        "seed": seed,
        "dataset": {key: dataset[key] for key in ("dataset_version", "catalog_version", "fingerprint")},
        "entities": {name: len(files[f"entities/{name}.json"]) for name in repository.CLASSES},
        "graph": {
            "asserted": len(asserted),
            "inferred": len(inferred),
            "by_rule": {rule: sum(p["rule"] == rule for p in proofs) for rule in ("R1", "R2", "R3")},
        },
    }
    return files


def render(data: Any) -> str:
    """Stable JSON text (API key order kept, compact, trailing newline)."""
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"


def write_snapshot(out: Path = DEFAULT_OUT, seed: int = SEED) -> int:
    """Write the snapshot under ``out`` (replacing generated files); return the file count."""
    files = build_snapshot(seed)
    for sub in ("entities", "entity", "reason"):
        for old in (out / sub).rglob("*.json") if (out / sub).exists() else ():
            old.unlink()
    for rel, data in files.items():
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render(data), encoding="utf-8")
    return len(files)


AGENT_EXAMPLES = ("What does PART-0004 depend on?", "Is FSE-001 a Person?", "Tell me about SYS-999")
LOCAL_API = "http://localhost:8000"


def record_agent_examples(out: Path = DEFAULT_OUT, api: str = LOCAL_API) -> int:
    """Record real answers from a RUNNING local API (POST /agent) to agent-examples.json.

    Nothing here is synthesised: each entry is the API's response, stored with
    the date and model it came from, so the static site can label it as a
    recorded run. Needs the local stack (API + Ollama) up.
    """
    import urllib.request

    from medgraph.agent.agent import LLMConfig

    runs = []
    for question in AGENT_EXAMPLES:
        request = urllib.request.Request(
            f"{api}/agent", data=json.dumps({"question": question}).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            runs.append({"question": question, "result": json.loads(response.read())})
    record = {
        "recorded_on": date.today().isoformat(),
        "model": LLMConfig.from_env().model,
        "note": "Recorded from the local agent. Not a live call.",
        "runs": runs,
    }
    (out / "agent-examples.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(runs)


def main() -> None:
    """CLI: write the snapshot, or with --agent-examples record agent runs.

    An optional positional argument sets the output directory.
    """
    args = [a for a in sys.argv[1:] if a != "--agent-examples"]
    out = Path(args[0]).resolve() if args else DEFAULT_OUT
    if "--agent-examples" in sys.argv[1:]:
        print(f"recorded {record_agent_examples(out)} agent runs to {out / 'agent-examples.json'}")
        return
    count = write_snapshot(out)
    print(f"wrote {count} files to {out}")


if __name__ == "__main__":
    main()
