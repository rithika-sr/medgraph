import type { ReactNode } from "react";

import { ApiError } from "@/lib/api";

export function Loading({ what }: { what: string }) {
  return (
    <p role="status" className="flex items-center gap-2.5 py-2 text-sm text-muted">
      <span aria-hidden className="h-1.5 w-1.5 animate-pulse rounded-full bg-ink/40" />
      Loading {what}
    </p>
  );
}

export function ErrorMessage({ title, error }: { title: string; error: Error }) {
  const detail = error instanceof ApiError && error.status ? `${error.detail} (HTTP ${error.status})` : error.message;
  return (
    <div role="alert" className="rounded-panel border border-red-200 bg-red-50/60 px-5 py-4 text-sm">
      <p className="font-medium text-red-900">{title}</p>
      <p className="mt-1 break-words text-red-800/80">{detail}</p>
    </div>
  );
}

/** A calm notice for expected outcomes: unknown type, bad ID, not found, no results. */
export function Notice({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-panel bg-mist px-5 py-4 text-sm">
      <p className="font-medium">{title}</p>
      {children && <div className="mt-1.5 leading-relaxed text-muted">{children}</div>}
    </div>
  );
}

/** Small muted text for an empty list inside a panel. */
export function Empty({ children }: { children: ReactNode }) {
  return <p className="text-sm text-muted">{children}</p>;
}
