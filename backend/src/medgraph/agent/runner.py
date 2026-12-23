"""Runs registered tools for one agent request: validation, memo, ledger and trace.

Both the deterministic routes and the model-assisted loop call tools through
one ``ToolRunner``, so every tool result in a request goes through the same
argument validation, the same evidence ledger and the same trace.

Identical calls (same tool, same validated arguments) within one request run
once: the second call returns the first result and its evidence IDs, and the
trace marks it ``cached``. Nothing is kept between requests.
"""

from __future__ import annotations

import json
import time
from typing import Any

from medgraph.agent.tools import ToolArgumentError, get_tool
from medgraph.verification.ledger import EvidenceLedger


class ToolRunner:
    def __init__(self, ledger: EvidenceLedger, trace: list[dict[str, Any]], prefix: str = "call") -> None:
        self.ledger = ledger
        self.trace = trace
        self.prefix = prefix
        self.memo: dict[str, tuple[dict[str, Any], list[str]]] = {}
        self.stats = {"tool_calls": 0, "cached_calls": 0, "tool_errors": 0, "tool_ms": 0.0, "retrieval_ms": 0.0}

    def _id(self) -> str:
        return f"{self.prefix}-{len(self.trace) + 1}"

    def call(self, name: str, raw_args: str | dict | None, *, origin: str) -> tuple[dict[str, Any], list[str]]:
        """Run one tool call. Returns (content for a model, evidence IDs). Raises ToolArgumentError when invalid.

        ``origin`` is "route" or "model": who chose the call. Tool failures
        are returned as {"error": ...} and never produce evidence.
        """
        call_id = self._id()
        try:
            tool = get_tool(name)
            args = tool.parse(raw_args)
        except ToolArgumentError as exc:
            self.trace.append({"tool": name, "args": raw_args, "error": str(exc), "tool_call_id": call_id,
                               "origin": origin})
            self.ledger.register_error(call_id, name, str(exc))
            self.stats["tool_errors"] += 1
            raise
        dumped = args.model_dump()
        key = name + json.dumps(dumped, sort_keys=True, default=str)
        if key in self.memo:
            result, ids = self.memo[key]
            self.trace.append({"tool": name, "args": dumped, "result": result, "tool_call_id": call_id,
                               "evidence_ids": ids, "cached": True, "origin": origin})
            self.stats["cached_calls"] += 1
            return {**result, "evidence": {i: self.ledger.index([self.ledger.get(i)])[i] for i in ids}}, ids
        started = time.perf_counter()
        self.stats["tool_calls"] += 1
        try:
            result = tool.run(args)
        except Exception as exc:  # noqa: BLE001 - tool or infrastructure failure: report, never invent
            error = f"Tool failed: {type(exc).__name__}: {exc}"
            self.trace.append({"tool": name, "args": dumped, "error": error, "tool_call_id": call_id,
                               "origin": origin})
            self.ledger.register_error(call_id, name, error)
            self.stats["tool_errors"] += 1
            return {"error": error}, []
        finally:
            elapsed = (time.perf_counter() - started) * 1000
            self.stats["tool_ms"] += elapsed
            if name == "search_knowledge":
                self.stats["retrieval_ms"] += elapsed
        items = self.ledger.register(call_id, name, dumped, result)
        ids = [e.evidence_id for e in items]
        self.memo[key] = (result, ids)
        self.trace.append({"tool": name, "args": dumped, "result": result, "tool_call_id": call_id,
                           "evidence_ids": ids, "origin": origin})
        return {**result, "evidence": self.ledger.index(items)}, ids
