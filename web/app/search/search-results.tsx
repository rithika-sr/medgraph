"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMemo } from "react";

import { PageHeader } from "@/components/page-header";
import { SearchForm } from "@/components/search-form";
import { ErrorMessage, Loading, Notice } from "@/components/status";
import { search } from "@/lib/api";
import { useApi } from "@/lib/use-api";

const LIMIT = 50;

export function SearchResults() {
  const q = (useSearchParams().get("q") ?? "").trim().slice(0, 100);
  const request = useMemo(() => (q ? () => search(q, LIMIT) : null), [q]);
  const state = useApi(request);

  return (
    <main className="space-y-6">
      <PageHeader
        crumbs={[{ label: "Explore", href: "/explore" }, { label: "Search" }]}
        title="Search"
        description="Case-insensitive match on entity names and titles."
      />
      {/* key: reset the input when the URL's query changes */}
      <SearchForm key={q} defaultValue={q} />

      {state.status === "idle" && <Notice title="Type a name or title and press Search." />}
      {state.status === "loading" && <Loading what="results" />}
      {state.status === "error" && <ErrorMessage title="Search failed" error={state.error} />}
      {state.status === "ok" && state.data.length === 0 && <Notice title={`No matches for "${q}".`} />}
      {state.status === "ok" && state.data.length > 0 && (
        <section className="space-y-2">
          <p className="text-sm text-neutral-500">
            {state.data.length} {state.data.length === 1 ? "match" : "matches"} for &quot;{q}&quot;
            {state.data.length === LIMIT && ` (first ${LIMIT})`}
          </p>
          <ul data-testid="search-results" className="divide-y divide-neutral-200 overflow-hidden rounded-lg border border-neutral-200 bg-white dark:divide-neutral-800 dark:border-neutral-800 dark:bg-neutral-950">
            {state.data.map((hit) => (
              <li key={`${hit.class}/${hit.id}`}>
                <Link
                  href={`/entity/${hit.class}/${hit.id}`}
                  className="flex flex-col gap-0.5 px-4 py-2.5 hover:bg-neutral-50 sm:flex-row sm:items-baseline sm:gap-4 dark:hover:bg-neutral-900"
                >
                  <span className="w-28 shrink-0 font-mono text-sm text-accent-700 dark:text-accent-300">{hit.id}</span>
                  <span className="w-44 shrink-0 font-mono text-xs text-neutral-500">{hit.class}</span>
                  <span className="text-sm">{hit.label}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}
