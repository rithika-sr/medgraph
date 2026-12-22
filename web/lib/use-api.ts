"use client";

// Minimal data hook: runs one request, tracks loading / data / error.
// Pass a memoised request (useMemo) or null to skip; a new request restarts it.

import { useEffect, useState } from "react";

export type ApiState<T> =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "ok"; data: T }
  | { status: "error"; error: Error };

type Settled<T> = { status: "ok"; data: T } | { status: "error"; error: Error };

export function useApi<T>(request: (() => Promise<T>) | null): ApiState<T> {
  const [result, setResult] = useState<{ request: () => Promise<T>; state: Settled<T> } | null>(null);

  useEffect(() => {
    if (request === null) return;
    let active = true;
    request().then(
      (data) => {
        if (active) setResult({ request, state: { status: "ok", data } });
      },
      (error: unknown) => {
        const err = error instanceof Error ? error : new Error(String(error));
        if (active) setResult({ request, state: { status: "error", error: err } });
      },
    );
    return () => {
      active = false;
    };
  }, [request]);

  if (request === null) return { status: "idle" };
  return result && result.request === request ? result.state : { status: "loading" };
}
