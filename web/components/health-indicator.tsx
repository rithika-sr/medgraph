"use client";

import { useMemo } from "react";

import { health } from "@/lib/api";
import { useApi } from "@/lib/use-api";

/** Small backend-connectivity dot for the header. */
export function HealthIndicator() {
  const request = useMemo(() => health, []);
  const state = useApi(request);
  const ok = state.status === "ok" && state.data.status === "ok";
  const failed = state.status === "error" || (state.status === "ok" && !ok);
  const label = ok ? "Backend connected" : failed ? "Backend unreachable" : "Checking backend…";
  return (
    <span
      data-testid="backend-status"
      data-state={ok ? "connected" : failed ? "error" : "checking"}
      title={state.status === "error" ? state.error.message : label}
      className="flex items-center gap-1.5 text-xs text-neutral-500"
    >
      <span
        aria-hidden
        className={`h-2 w-2 rounded-full ${ok ? "bg-green-600" : failed ? "bg-red-600" : "bg-neutral-400"}`}
      />
      <span className={ok ? "text-green-700 dark:text-green-500" : failed ? "text-red-600" : ""}>{label}</span>
    </span>
  );
}
