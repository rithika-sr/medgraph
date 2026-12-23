"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMemo } from "react";

import { Container } from "@/components/container";
import { EntityRows } from "@/components/entity-rows";
import { PageHeader } from "@/components/page-header";
import { SearchForm } from "@/components/search-form";
import { ErrorMessage, Loading, Notice } from "@/components/status";
import { search, type ClassName, type EntitySummary } from "@/lib/api";
import { CLASS_INFO } from "@/lib/classes";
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
          {state.status === "idle" && <Suggestions />}
          {state.status === "loading" && <Loading what="results" />}
          {state.status === "error" && <ErrorMessage title="Search failed" error={state.error} />}
          {state.status === "ok" && state.data.length === 0 && (
            <Notice title={`Nothing matches "${q}".`}>Try a part, a model, or a symptom, such as pump or sensor.</Notice>
          )}
          {state.status === "ok" && state.data.length > 0 && (
            <section className="space-y-12">
              <p className="text-sm text-muted">
                <span className="text-ink tabular-nums">{state.data.length}</span> {state.data.length === 1 ? "match" : "matches"} for{" "}
                <span className="text-ink">&ldquo;{q}&rdquo;</span>
                {state.data.length === LIMIT && ` (first ${LIMIT})`}, matched on names and titles.
              </p>
              <div data-testid="search-results" className="space-y-12">
                {groupByClass(state.data).map(([cls, rows]) => (
                  <section key={cls} aria-labelledby={`group-${cls}`}>
                    <h2 id={`group-${cls}`} className="mb-3 flex items-baseline gap-2 text-[15px] font-medium">
                      {CLASS_INFO[cls].title}
                      <span className="text-[13px] font-normal text-faint tabular-nums">{rows.length}</span>
                    </h2>
                    <EntityRows rows={rows} highlight={q} />
                  </section>
                ))}
              </div>
            </section>
          )}
        </div>
      </Container>
    </main>
  );
}

/** Results in the order the API ranked them, gathered under their kind of record. */
function groupByClass(rows: EntitySummary[]): [ClassName, EntitySummary[]][] {
  const groups = new Map<ClassName, EntitySummary[]>();
  for (const row of rows) groups.set(row.class, [...(groups.get(row.class) ?? []), row]);
  return [...groups];
}

const SUGGESTIONS = ["pump", "valve", "ventilator", "alarm", "detector"];

function Suggestions() {
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <span className="mr-1 text-muted">Names and titles, any part of the word. Try</span>
      {SUGGESTIONS.map((term) => (
        <Link
          key={term}
          href={`/search?q=${term}`}
          className="rounded-md px-2.5 py-1 text-muted ring-1 ring-line transition-colors hover:text-ink hover:ring-line-strong"
        >
          {term}
        </Link>
      ))}
    </div>
  );
}
