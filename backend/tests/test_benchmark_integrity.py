"""Benchmark integrity safeguards for Mission 04.

Evaluation answers must never be runtime inputs, nor reachable through the
agent's tools or the API. These tests enforce that by source scan and by
import graph. The separation is procedural: the answer files are in the
repository, so this is not a technically blind test (see
docs/evaluation/verification/BENCHMARK_INTEGRITY.md).
"""

import json
import subprocess
import sys
from pathlib import Path

from medgraph.evaluation import dev_eval, verification_benchmark

SRC = Path(__file__).resolve().parents[1] / "src" / "medgraph"
RUNTIME = [SRC / "api", SRC / "agent", SRC / "verification", SRC / "understanding", SRC / "retrieval"]
FORBIDDEN = ("data/questions", "medgraph.corpus", "medgraph.evaluation", "annotations.jsonl", "reference_answer",
             "splits.jsonl")


def runtime_files():
    files = [p for d in RUNTIME for p in d.rglob("*.py")] + [SRC / "snapshot.py"]
    assert len(files) > 10
    return files


def test_runtime_code_never_names_the_corpus_or_the_evaluation_harness():
    for path in runtime_files():
        text = path.read_text(encoding="utf-8")
        for word in FORBIDDEN:
            assert word not in text, (path, word)


def test_importing_the_runtime_never_loads_corpus_or_evaluation_modules():
    code = ("import sys; import medgraph.api.app, medgraph.agent.agent, medgraph.verification.render, "
            "medgraph.snapshot, medgraph.agent.router, medgraph.understanding.spec, "
            "medgraph.understanding.retrieval, medgraph.understanding.relevance; "
            "print([m for m in sys.modules if m.startswith(('medgraph.corpus', 'medgraph.evaluation'))])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]", out.stdout


def test_agent_tools_are_the_fixed_six_and_read_no_files():
    from medgraph.agent import tools

    # Mission 05A added search_knowledge, which reads the verified in-memory rows (ADR 0008).
    assert sorted(tools.TOOLS) == ["get_entity", "get_relationship", "list_entities", "reason_about",
                                   "search_entities", "search_knowledge"]
    for path in [SRC / "agent" / "tools.py", SRC / "agent" / "router.py", SRC / "agent" / "runner.py",
                 *(SRC / "understanding").glob("*.py")]:
        text = path.read_text(encoding="utf-8")
        assert "open(" not in text and "read_text" not in text and "Path(" not in text, path


def test_dev_loader_skips_other_splits_without_parsing_them(tmp_path):
    (tmp_path / "splits.jsonl").write_text("\n".join(json.dumps(r) for r in [
        {"question_id": "QC-1", "split": "dev"}, {"question_id": "QC-2", "split": "heldout"},
        {"question_id": "QC-3", "split": "challenge"}]) + "\n")
    (tmp_path / "questions.jsonl").write_text("\n".join(json.dumps({"question_id": q, "text": q}) for q in
                                                        ("QC-1", "QC-2", "QC-3")) + "\n")
    # Held-out and challenge annotation lines are not valid JSON: parsing them would raise.
    (tmp_path / "annotations.jsonl").write_text(
        json.dumps({"question_id": "QC-1", "expected_structured_claims": []}) + "\n"
        + '{"question_id": "QC-2", BROKEN\n{"question_id": "QC-3", BROKEN\n')
    rows = dev_eval.load_dev(tmp_path)
    assert [r["question_id"] for r in rows] == ["QC-1"]


def test_dev_loader_on_the_real_corpus_returns_dev_only():
    dev = dev_eval.dev_question_ids()
    rows = dev_eval.load_dev()
    assert len(rows) == len(dev) == 506
    assert {r["question_id"] for r in rows} == dev


def test_evaluation_outputs_are_written_outside_the_frozen_corpus():
    for out in (dev_eval.OUT, verification_benchmark.OUT):
        assert "docs/evaluation/verification" in out.as_posix()
        assert "data/questions" not in out.as_posix()
