"use client";

import { useMemo } from "react";

import { DATA_MODE, health } from "@/lib/api";
import { useApi } from "@/lib/use-api";

/** Subtle backend-connectivity dot for the footer (a static label in static mode). */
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
      <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-neutral-400" />
      <span>Static snapshot</span>
    </span>
  );
}

function LiveIndicator() {
  const request = useMemo(() => health, []);
  const state = useApi(request);
  const ok = state.status === "ok" && state.data.status === "ok";
  const failed = state.status === "error" || (state.status === "ok" && !ok);
  const label = ok ? "API connected" : failed ? "API unreachable" : "Checking API…";
  return (
    <span
      data-testid="backend-status"
      data-state={ok ? "connected" : failed ? "error" : "checking"}
      title={state.status === "error" ? state.error.message : label}
      className="flex items-center gap-1.5"
    >
      <span
        aria-hidden
        className={`h-1.5 w-1.5 rounded-full ${ok ? "bg-accent-500" : failed ? "bg-red-500" : "bg-neutral-400"}`}
      />
      <span>{label}</span>
    </span>
  );
}
