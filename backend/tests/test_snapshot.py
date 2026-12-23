"""The web app's static snapshot matches what the API code returns today.

Regenerate it after any data or API change with:
    uv run python -m medgraph.snapshot
"""

import json

from medgraph.snapshot import DEFAULT_OUT, build_snapshot, render, to_sqlite


def test_to_sqlite_dequalifies_tables_and_rewrites_ilike():
    sql = "SELECT name FROM MEDGRAPH_DB.CORE.PARTS WHERE name ILIKE ? ESCAPE '!'"
    assert to_sqlite(sql) == "SELECT name FROM PARTS WHERE name LIKE ? ESCAPE '!'"


def test_committed_snapshot_is_up_to_date():
    files = build_snapshot()
    stale = [rel for rel, data in files.items()
             if not (DEFAULT_OUT / rel).is_file() or (DEFAULT_OUT / rel).read_text(encoding="utf-8") != render(data)]
    assert not stale, f"web/public/snapshot is stale ({len(stale)} files); run: uv run python -m medgraph.snapshot"


def test_snapshot_has_no_extra_generated_files():
    expected = set(build_snapshot())
    on_disk = {p.relative_to(DEFAULT_OUT).as_posix() for p in DEFAULT_OUT.rglob("*.json")}
    # agent-examples.json is recorded separately; insights.json and evaluation.json come from
    # medgraph.insights, and tests/test_insights.py checks that they are current.
    extra = on_disk - expected - {"agent-examples.json", "insights.json", "evaluation.json"}
    assert not extra, f"unexpected snapshot files: {sorted(extra)[:5]}"


def test_recorded_agent_runs_match_current_data():
    """A recorded run is only shown if replaying its tool calls today gives the same results.

    The model is not called: only the deterministic tools are replayed, against
    the same seed-42 data the static demo serves.
    """
    from medgraph.agent.tools import get_tool
    from medgraph.snapshot import snapshot_api

    record = json.loads((DEFAULT_OUT / "agent-examples.json").read_text(encoding="utf-8"))
    assert record["runs"]
    with snapshot_api(42):
        for run in record["runs"]:
            for step in run["result"]["trace"]:
                now = json.loads(json.dumps(get_tool(step["tool"])(**step["args"]), default=str))
                assert now == step["result"], f"stale recorded run: {run['question']}"


def test_recorded_agent_runs_name_the_verified_dataset_they_came_from():
    """Recorded runs carry the identity the recording API had verified; it must be today's expected dataset."""
    from medgraph import manifest as mf
    from medgraph.agent.tools import TOOLS
    from medgraph.snapshot import AGENT_EXAMPLES

    record = json.loads((DEFAULT_OUT / "agent-examples.json").read_text(encoding="utf-8"))
    assert record["dataset"] == mf.identity_summary(mf.load_expected_manifest())
    assert record["source"] in ("offline", "snowflake")
    assert record["model"] and record["tools"] == sorted(TOOLS)
    assert [r["question"] for r in record["runs"]] == list(AGENT_EXAMPLES)
    assert all(r["result"]["grounded"] for r in record["runs"])


def test_recorded_agent_runs_use_the_verified_claims_contract():
    """Mission 04: recorded runs carry the claim-level contract; legacy runs are not shown as verified."""
    from medgraph.snapshot import AGENT_CONTRACT
    from medgraph.verification.contracts import AgentResponse

    record = json.loads((DEFAULT_OUT / "agent-examples.json").read_text(encoding="utf-8"))
    assert record["contract"] == AGENT_CONTRACT
    for run in record["runs"]:
        AgentResponse(**run["result"])  # the full public contract, nothing more
        assert "model_draft" not in run["result"] and "withheld_draft" not in run["result"]


def test_recorded_claims_still_verify_the_same_way_today():
    """Rebuild each run's evidence ledger from its recorded trace and re-run the verifier.

    The model is not called. Statuses and rendered text must match the recording,
    so a recorded answer is never shown with a verification that no longer holds.
    """
    from medgraph.snapshot import snapshot_api
    from medgraph.verification.contracts import Claim
    from medgraph.verification.ledger import EvidenceLedger
    from medgraph.verification.render import render_claim
    from medgraph.verification.trusted import dataset_view
    from medgraph.verification.verifier import verify_claim

    record = json.loads((DEFAULT_OUT / "agent-examples.json").read_text(encoding="utf-8"))
    with snapshot_api(42):
        view = dataset_view()
        for run in record["runs"]:
            ledger = EvidenceLedger(view.identity)
            for step in run["result"]["trace"]:
                # A cached step (Mission 05A memo) reused an earlier call's evidence; it registered nothing new.
                if "result" in step and not step.get("cached"):
                    ledger.register(step["tool_call_id"], step["tool"], step["args"], step["result"])
            for recorded in run["result"]["claims"]:
                again = verify_claim(Claim(**recorded["claim"]), ledger, view)
                assert again.status == recorded["status"], (run["question"], recorded["claim"])
                if again.status == "supported" and recorded["claim"]["claim_id"].startswith("C"):
                    assert render_claim(again, view, ledger) == recorded["rendered"]
