"use client";

import { useSearchParams } from "next/navigation";
import { useMemo } from "react";

import { Container } from "@/components/container";
import { EntityRows } from "@/components/entity-rows";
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
    <main>
      <Container>
        <PageHeader crumbs={[{ label: "Explore", href: "/explore" }, { label: "Search" }]} title="Search." />
        {/* key: reset the input when the URL's query changes */}
        <SearchForm key={q} defaultValue={q} autoFocus={!q} />

        <div className="mt-14">
          {state.status === "idle" && <p className="text-sm text-muted">Names and titles, any part of the word.</p>}
          {state.status === "loading" && <Loading what="results" />}
          {state.status === "error" && <ErrorMessage title="Search failed" error={state.error} />}
          {state.status === "ok" && state.data.length === 0 && (
            <Notice title={`Nothing matches "${q}".`}>Try a part, a model, or a symptom, such as pump or sensor.</Notice>
          )}
          {state.status === "ok" && state.data.length > 0 && (
            <section className="space-y-5">
              <p className="text-sm text-muted">
                <span className="text-ink tabular-nums">{state.data.length}</span> {state.data.length === 1 ? "match" : "matches"} for{" "}
                <span className="text-ink">&ldquo;{q}&rdquo;</span>
                {state.data.length === LIMIT && ` (first ${LIMIT})`}
              </p>
              <EntityRows rows={state.data} showClass testId="search-results" />
            </section>
          )}
        </div>
      </Container>
    </main>
  );
}
