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
the local stack running, ``--agent-examples [--api URL | --in-process]`` records real answers to the
three example questions into agent-examples.json, labelled as recordings.
"""

from __future__ import annotations

import json
import sys
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any, Iterator

from fastapi.testclient import TestClient

from medgraph.api import repository
from medgraph.offline_db import SnapshotConnection, to_sqlite  # noqa: F401 (re-exported)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "web" / "public" / "snapshot"
SEED = 42

@contextmanager
def snapshot_api(seed: int = SEED) -> Iterator[TestClient]:
    """A TestClient for the real API in offline mode, verified like any other start.

    The offline source is the seed-42 data, the only seed with an expected manifest.
    """
    import os

    from medgraph.api.app import app
    from medgraph.api.readiness import STATE
    from medgraph.reconcile import SOURCE_ENV

    if seed != SEED:
        raise ValueError(f"the offline source and expected manifest exist for seed {SEED} only")
    previous = os.environ.get(SOURCE_ENV)
    os.environ[SOURCE_ENV] = "offline"
    STATE.reset()
    try:
        result = STATE.check(force=True)
        if not result.ready:
            raise RuntimeError(f"offline source is {result.status}: {'; '.join(result.reasons)}")
        yield TestClient(app)
    finally:
        if previous is None:
            os.environ.pop(SOURCE_ENV, None)
        else:
            os.environ[SOURCE_ENV] = previous
        STATE.reset()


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

        asserted, inferred, proofs = knowledge_graph()  # the graph the routes above served
    from medgraph import manifest as mf

    expected = mf.load_expected_manifest()
    graph = mf.graph_identity(asserted, inferred, proofs)
    if graph["fingerprint"] != expected["reasoning"]["fingerprint"]:
        raise RuntimeError("snapshot graph differs from the expected manifest")
    files["manifest.json"] = {
        "source": "medgraph.snapshot: seed-42 synthetic data through the read-only API routes (offline source)",
        "seed": seed,
        "dataset": {**mf.identity_summary(expected), "catalog_version": expected["dataset"]["catalog_version"]},
        "entities": {name: len(files[f"entities/{name}.json"]) for name in repository.CLASSES},
        "graph": {key: graph[key] for key in ("asserted", "inferred", "by_rule")},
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


AGENT_EXAMPLES = (
    "What does PART-0004 depend on?",
    "What depends on PART-0004?",
    "Is FSE-001 a Person?",
    "Tell me about SYS-999",
    "Our CT scanner shows a tube overheating warning. How do I fix it?",
    "Is the interim gantry speed limit on the CX-64 still in place?",
    # A documentation gap: no article or procedure covers any part of the infusion pump (IP-3).
    "How do I repair the peristaltic mechanism on the IP-3?",
    # A typed comparison (Mission 05): both values, and the statement that the data defines no order.
    "Is PART-0004 more critical than PART-0005?",
    # No route reads these two, so they show the model-assisted path; in the second, one claim fails
    # verification and is withheld.
    "Is there an article about image ghosting on the MR-15?",
    "Who was assigned to WO-0058, and is it closed?",
)
LOCAL_API = "http://localhost:8000"


AGENT_CONTRACT = "agent-response/3"  # Mission 05A: adds route, question, relevance, completeness, execution


def record_agent_examples(out: Path = DEFAULT_OUT, api: str = LOCAL_API, *, in_process: bool = False) -> int:
    """Record real answers of the local agent to agent-examples.json.

    Nothing here is synthesised: each entry is a real agent response, stored
    with the date, the model, the tool set, the response contract and the
    dataset identity it came from, so the static site can label it as a
    recorded run. Two ways to record, both refusing unless the source is
    verified as the expected dataset:
    - from a RUNNING local API (POST /agent), the default;
    - ``in_process``: call the agent in this process against the configured
      source (MEDGRAPH_SOURCE), with the same readiness check the API uses.
    Only the public response fields are stored; the model's unverified draft is not.
    """
    import urllib.error
    import urllib.request

    from medgraph import manifest as mf
    from medgraph.agent.agent import LLMConfig
    from medgraph.agent.tools import TOOLS
    from medgraph.verification.contracts import AgentResponse

    expected = mf.identity_summary(mf.load_expected_manifest())
    if in_process:
        from medgraph.agent.agent import answer
        from medgraph.api.readiness import STATE

        check = STATE.check()
        if not check.ready or check.expected != expected:
            raise RuntimeError(f"source is {check.status}, not the expected dataset: nothing recorded")
        mode = check.source

        def ask(question: str) -> dict:
            return answer(question)
    else:
        try:
            with urllib.request.urlopen(f"{api}/ready", timeout=30) as response:
                ready = json.loads(response.read())
        except urllib.error.HTTPError as exc:  # 503 carries the report
            ready = json.loads(exc.read())
        if ready.get("status") != "ready" or ready.get("dataset") != expected:
            raise RuntimeError(f"API source is {ready.get('status')}, not the expected dataset: nothing recorded")
        mode = ready["mode"]

        def ask(question: str) -> dict:
            request = urllib.request.Request(
                f"{api}/agent", data=json.dumps({"question": question}).encode(),
                headers={"Content-Type": "application/json"}, method="POST",
            )
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.loads(response.read())

    runs = []
    for question in AGENT_EXAMPLES:
        result = ask(question)
        public = AgentResponse(**{k: result[k] for k in AgentResponse.model_fields}).model_dump(mode="json")
        runs.append({"question": question, "result": json.loads(json.dumps(public, default=str))})
    record = {
        "contract": AGENT_CONTRACT,
        "recorded_on": date.today().isoformat(),
        "model": LLMConfig.from_env().model,
        "source": mode,
        "dataset": expected,
        "tools": sorted(TOOLS),
        "note": "Recorded from the local agent. Not a live call. A test replays each recorded tool call "
                "and re-runs the claim verifier on the recorded claims against the current dataset. "
                "Each run's route says whether a deterministic route or the model produced it; "
                "execution.model_calls is 0 for a routed run.",
        "runs": runs,
    }
    (out / "agent-examples.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(runs)


def main() -> None:
    """CLI: write the snapshot, or with --agent-examples record agent runs.

    An optional positional argument sets the output directory.
    """
    argv = sys.argv[1:]
    api = LOCAL_API
    if "--api" in argv:
        i = argv.index("--api")
        api = argv[i + 1].rstrip("/")
        del argv[i:i + 2]
    in_process = "--in-process" in argv
    args = [a for a in argv if a not in ("--agent-examples", "--in-process")]
    out = Path(args[0]).resolve() if args else DEFAULT_OUT
    if "--agent-examples" in argv:
        count = record_agent_examples(out, api, in_process=in_process)
        print(f"recorded {count} agent runs to {out / 'agent-examples.json'}")
        return
    count = write_snapshot(out)
    print(f"wrote {count} files to {out}")


if __name__ == "__main__":
    main()
