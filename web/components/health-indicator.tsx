"use client";

import { useMemo } from "react";

import { health } from "@/lib/api";
import { useApi } from "@/lib/use-api";

/** Subtle backend-connectivity dot for the footer. */
export function HealthIndicator() {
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
