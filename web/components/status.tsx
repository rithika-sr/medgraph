import type { ReactNode } from "react";

import { ApiError } from "@/lib/api";

const BOX = "rounded-lg border px-4 py-3 text-sm";

export function Loading({ what }: { what: string }) {
  return (
    <p role="status" className="flex items-center gap-2 text-sm text-neutral-500">
      <span aria-hidden className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent-500" />
      Loading {what}…
    </p>
  );
}

export function ErrorMessage({ title, error }: { title: string; error: Error }) {
  const detail = error instanceof ApiError && error.status ? `${error.detail} (HTTP ${error.status})` : error.message;
  return (
    <div role="alert" className={`${BOX} border-red-200 bg-red-50 text-red-800 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300`}>
      <p className="font-medium">{title}</p>
      <p className="mt-1 break-words text-red-700 dark:text-red-400">{detail}</p>
    </div>
  );
}

/** A calm notice for expected outcomes: unknown type, bad ID, not found, no results. */
export function Notice({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className={`${BOX} border-neutral-200 bg-white dark:border-neutral-800 dark:bg-neutral-950`}>
      <p className="font-medium">{title}</p>
      {children && <div className="mt-1 text-neutral-600 dark:text-neutral-400">{children}</div>}
    </div>
  );
}

/** Small muted text for an empty list inside a panel. */
export function Empty({ children }: { children: ReactNode }) {
  return <p className="text-sm text-neutral-500">{children}</p>;
}
