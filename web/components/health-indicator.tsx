"use client";

import { useMemo } from "react";

import { DATA_MODE, readiness } from "@/lib/api";
import { useApi } from "@/lib/use-api";

/** Subtle backend-readiness dot for the footer (a static label in static mode). */
export function HealthIndicator() {
  return DATA_MODE === "static" ? <StaticIndicator /> : <LiveIndicator />;
}

function StaticIndicator() {
  return (
    <span
      data-testid="backend-status"
      data-state="static"
      title="This hosted demo reads a built-in snapshot of the synthetic data. No backend is running."
      className="flex items-center gap-1.5"
    >
      <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-faint" />
      <span>Static snapshot</span>
    </span>
  );
}

const NOT_READY_LABELS: Record<string, string> = {
  mismatch: "Data mismatch",
  unavailable: "Data source unavailable",
  unverified: "Data unverified",
};

/** Readiness, not just liveness: the API can be up while its data source is not verified. */
function LiveIndicator() {
  const request = useMemo(() => readiness, []);
  const state = useApi(request);
  const ok = state.status === "ok" && state.data.status === "ready";
  const failed = state.status === "error" || (state.status === "ok" && !ok);
  const label = ok
    ? "API connected"
    : state.status === "ok"
      ? (NOT_READY_LABELS[state.data.status] ?? "API not ready")
      : failed
        ? "API unreachable"
        : "Checking API";
  const title =
    state.status === "error"
      ? state.error.message
      : state.status === "ok"
        ? ok
          ? `Dataset ${state.data.dataset?.version ?? "?"} verified (${state.data.mode})`
          : (state.data.reasons[0] ?? label)
        : label;
  return (
    <span
      data-testid="backend-status"
      data-state={ok ? "connected" : failed ? "error" : "checking"}
      title={title}
      className="flex items-center gap-1.5"
    >
      <span
        aria-hidden
        className={`h-1.5 w-1.5 rounded-full ${ok ? "bg-ok" : failed ? "bg-bad" : "bg-faint"}`}
      />
      <span>{label}</span>
    </span>
  );
}
