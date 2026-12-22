"use client";

// Health check: runs in the browser so it proves the frontend can reach the
// backend across origins (CORS), not just that a server can.
import { useEffect, useState } from "react";

import { API_BASE_URL, health } from "@/lib/api";

type Status =
  | { state: "checking" }
  | { state: "connected" }
  | { state: "error"; message: string };

export default function Home() {
  const [status, setStatus] = useState<Status>({ state: "checking" });

  useEffect(() => {
    let active = true;
    health()
      .then((result) => {
        if (!active) return;
        setStatus(
          result.status === "ok"
            ? { state: "connected" }
            : { state: "error", message: `Unexpected status: ${result.status}` },
        );
      })
      .catch((error: unknown) => {
        if (active) setStatus({ state: "error", message: error instanceof Error ? error.message : String(error) });
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <main className="mx-auto w-full max-w-2xl px-6 py-16">
      <h1 className="text-2xl font-semibold">MedGraph</h1>
      <p className="mt-1 text-sm text-neutral-500">API: {API_BASE_URL}</p>
      <p data-testid="backend-status" data-state={status.state} className="mt-6 font-medium">
        {status.state === "checking" && <span className="text-neutral-500">Backend: checking…</span>}
        {status.state === "connected" && <span className="text-green-600">Backend: connected</span>}
        {status.state === "error" && <span className="text-red-600">Backend error: {status.message}</span>}
      </p>
    </main>
  );
}
