import type { ReactNode } from "react";

import { ApiError } from "@/lib/api";

export function Loading({ what }: { what: string }) {
  return <p className="text-sm text-neutral-500">Loading {what}…</p>;
}

export function ErrorMessage({ title, error }: { title: string; error: Error }) {
  const detail = error instanceof ApiError && error.status ? `${error.detail} (HTTP ${error.status})` : error.message;
  return (
    <div role="alert" className="rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-400">
      <p className="font-medium">{title}</p>
      <p className="mt-1 break-words">{detail}</p>
    </div>
  );
}

/** A calm notice for expected outcomes: unknown type, bad ID, not found, no results. */
export function Notice({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-md border border-neutral-200 bg-neutral-50 px-4 py-3 text-sm dark:border-neutral-800 dark:bg-neutral-900">
      <p className="font-medium">{title}</p>
      {children && <div className="mt-1 text-neutral-600 dark:text-neutral-400">{children}</div>}
    </div>
  );
}
