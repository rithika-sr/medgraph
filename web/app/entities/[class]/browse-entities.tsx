"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useMemo } from "react";

import { ErrorMessage, Loading, Notice } from "@/components/status";
import { CLASS_NAMES, isClassName, listEntities } from "@/lib/api";
import { CLASS_INFO } from "@/lib/classes";
import { useApi } from "@/lib/use-api";

const LIMIT = 200;

export function BrowseEntities() {
  const params = useParams<{ class: string }>();
  const className = decodeURIComponent(params.class);
  const valid = isClassName(className);
  const request = useMemo(() => (valid ? () => listEntities(className, LIMIT) : null), [valid, className]);
  const state = useApi(request);

  if (!valid) {
    return (
      <Notice title={`Unknown entity type "${className}"`}>
        Known types: <span className="font-mono">{CLASS_NAMES.join(", ")}</span>. <Link href="/" className="underline">Back to home</Link>
      </Notice>
    );
  }

  return (
    <main className="space-y-4">
      <div>
        <p className="text-sm text-neutral-500">
          <Link href="/" className="hover:underline">Home</Link> / <span className="font-mono">{className}</span>
        </p>
        <h1 className="mt-1 text-2xl font-semibold">{CLASS_INFO[className].title}</h1>
        <p className="text-sm text-neutral-600 dark:text-neutral-400">{CLASS_INFO[className].blurb}</p>
      </div>

      {state.status === "loading" && <Loading what={CLASS_INFO[className].title.toLowerCase()} />}
      {state.status === "error" && <ErrorMessage title={`Could not load ${className} entities`} error={state.error} />}
      {state.status === "ok" && state.data.length === 0 && <Notice title="No entities of this type." />}
      {state.status === "ok" && state.data.length > 0 && (
        <>
          <p className="text-sm text-neutral-500">
            {state.data.length} {state.data.length === 1 ? "entity" : "entities"}
            {state.data.length === LIMIT && ` (first ${LIMIT})`}
          </p>
          <ul data-testid="entity-list" className="divide-y divide-neutral-200 rounded-md border border-neutral-200 dark:divide-neutral-800 dark:border-neutral-800">
            {state.data.map((entity) => (
              <li key={entity.id}>
                <Link
                  href={`/entity/${className}/${entity.id}`}
                  className="flex flex-col gap-0.5 px-4 py-2.5 hover:bg-neutral-50 sm:flex-row sm:gap-4 dark:hover:bg-neutral-900"
                >
                  <span className="w-28 shrink-0 font-mono text-sm text-blue-700 dark:text-blue-400">{entity.id}</span>
                  <span className="text-sm">{entity.label}</span>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </main>
  );
}
