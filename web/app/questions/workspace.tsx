"use client";

// Question intelligence: coverage of the simulated demand, the information needs behind it,
// the predefined intent categories, and the clusters found from embeddings. All values come
// from public/snapshot/insights.json (python -m medgraph.insights), built from the demand
// partition only.
import Link from "next/link";
import { useMemo, useState, type ReactNode } from "react";

import { SectionHeading } from "@/components/page-header";
import { DATA_MODE } from "@/lib/api";
import { classForId } from "@/lib/ids";

type Ref = { id: string; label: string; class: string | null };
type Doc = { id: string; label: string; class: string; current: boolean; superseded_by: string[]; about: string };
type Need = {
  need_id: string;
  records: number;
  sessions: number;
  intent_id: string;
  intent: string;
  coverage: string;
  coverage_label: string;
  question: string;
  wordings: { text: string; records: number }[];
  systems: Ref[];
  components: (Ref & { system: string | null })[];
  documents: Doc[];
  records_named: Ref[];
  first_asked: string | null;
  last_asked: string | null;
};
type Cluster = {
  cluster: number;
  texts: number;
  records: number;
  medoid: string;
  examples: string[];
  reference_intent: { intent_id: string; name: string; share: number };
};
export type Insights = {
  corpus: { questions: number; partitions: Record<string, number> };
  demand: { records: number; sessions: number; needs: number; distinct_texts: number; from: string; to: string; top10_share: number };
  intents: { intent_id: string; name: string; records: number; needs: number }[];
  coverage_definitions: { key: string; label: string; meaning: string }[];
  coverage: { key: string; records: number; needs: number }[];
  needs: Need[];
  clusters: null | {
    embedder: { model: string; digest: string; dimensions: number };
    method: { linkage: string; min_average_similarity: number };
    texts: number;
    count: number;
    singletons: number;
    adjusted_rand_vs_reference_intents: number;
    clusters: Cluster[];
  };
};

/** Coverage colours: the accent for what the knowledge base answers, amber for gaps, greys for the rest. */
const SWATCH: Record<string, string> = {
  documented: "bg-accent-500",
  partial: "bg-accent-200",
  superseded: "bg-amber-200",
  gap: "bg-amber-500",
  not_in_dataset: "bg-neutral-300",
  ambiguous: "bg-neutral-500",
  out_of_scope: "bg-neutral-200",
};

const INTENT_LABEL: Record<string, string> = {
  troubleshoot_fix: "Fix a fault",
  entity_lookup: "Look up a record",
  incident_root_cause: "Incident root cause",
  procedure_lookup: "Find a procedure",
  diagnostic_checks: "What to check",
  current_revision: "Current revision",
  component_dependency: "Dependencies",
  likely_cause: "Likely cause",
  work_order_status: "Work order status",
  revision_history: "Revision history",
  out_of_domain: "Out of domain",
  superseded_guidance: "Superseded guidance",
};
const intentLabel = (name: string) => INTENT_LABEL[name] ?? name;
const fmt = (n: number) => n.toLocaleString("en-US");
const pct = (n: number, of: number) => `${Math.round((100 * n) / of)}%`;

export function Workspace({ data }: { data: Insights }) {
  return (
    <div className="space-y-24 pb-28 pt-16">
      <Coverage data={data} />
      <Needs data={data} />
      <Intents data={data} />
      {data.clusters && <Clusters clusters={data.clusters} />}
      <p className="max-w-3xl text-[13px] leading-relaxed text-faint">
        All questions and records are synthetic. Demand is a simulated log ({fmt(data.demand.records)} records from the
        open side of the corpus; the {fmt(data.corpus.partitions.heldout + data.corpus.partitions.challenge)} held-out
        and challenge questions are not shown or used here). Intents and coverage are reference labels assigned by
        rule from the dataset, not reviewed by a person. Documents are the ones the graph links to the equipment a
        question is about; a link is not proof that a document answers it.
      </p>
    </div>
  );
}

// --- Coverage ----------------------------------------------------------------------------------

function Coverage({ data }: { data: Insights }) {
  const total = data.demand.records;
  const defs = new Map(data.coverage_definitions.map((d) => [d.key, d]));
  return (
    <section aria-labelledby="coverage-title">
      <SectionHeading
        id="coverage-title"
        title="Can the knowledge base answer it?"
        description={`Each demand record, by the coverage of its information need. ${pct(data.demand.top10_share * total, total)} of records come from the ten most asked needs.`}
      />
      <div data-testid="coverage-bar" className="mt-8 flex h-3 overflow-hidden rounded-full" role="img"
        aria-label={data.coverage.map((c) => `${defs.get(c.key)?.label}: ${c.records} records`).join(", ")}>
        {data.coverage.map((c) => (
          <span key={c.key} className={SWATCH[c.key]} style={{ width: `${(100 * c.records) / total}%` }} />
        ))}
      </div>
      <dl className="mt-8 grid gap-x-10 gap-y-5 sm:grid-cols-2 lg:grid-cols-3">
        {data.coverage.map((c) => {
          const def = defs.get(c.key)!;
          return (
            <div key={c.key} className="flex gap-3">
              <span aria-hidden className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${SWATCH[c.key]}`} />
              <div>
                <dt className="flex items-baseline gap-2 text-sm font-medium">
                  {def.label}
                  <span className="font-normal tabular-nums text-muted">
                    {fmt(c.records)} {c.records === 1 ? "record" : "records"} · {c.needs} {c.needs === 1 ? "need" : "needs"}
                  </span>
                </dt>
                <dd className="mt-0.5 text-[13px] leading-relaxed text-muted">{def.meaning}</dd>
              </div>
            </div>
          );
        })}
      </dl>
    </section>
  );
}

// --- Information needs -------------------------------------------------------------------------

const FILTERS = ["all", "documented", "partial", "gap", "not_in_dataset", "ambiguous"] as const;
const FILTER_LABEL: Record<(typeof FILTERS)[number], string> = {
  all: "All",
  documented: "Documented",
  partial: "Partly documented",
  gap: "Gaps",
  not_in_dataset: "Not in the dataset",
  ambiguous: "Needs clarification",
};
const PAGE = 12;

function Needs({ data }: { data: Insights }) {
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>("all");
  const [showAll, setShowAll] = useState(false);
  const shown = useMemo(
    () => data.needs.filter((n) => filter === "all" || n.coverage === filter),
    [data.needs, filter],
  );
  const [selectedId, setSelectedId] = useState(data.needs[0]?.need_id);
  const selected = data.needs.find((n) => n.need_id === selectedId) ?? shown[0];
  const max = data.needs[0]?.records ?? 1;
  const list = showAll ? shown : shown.slice(0, PAGE);

  return (
    <section aria-labelledby="needs-title">
      <SectionHeading
        id="needs-title"
        title="Recurring information needs"
        description="Questions that ask for the same thing, in different words. Select one to see the equipment and documents behind it."
      />
      <div role="group" aria-label="Filter by coverage" className="mt-6 flex flex-wrap gap-2">
        {FILTERS.map((f) => {
          const count = f === "all" ? data.needs.length : data.needs.filter((n) => n.coverage === f).length;
          const active = f === filter;
          return (
            <button
              key={f}
              type="button"
              aria-pressed={active}
              onClick={() => {
                setFilter(f);
                setShowAll(false);
                const first = data.needs.find((n) => f === "all" || n.coverage === f);
                if (first) setSelectedId(first.need_id);
              }}
              className={`rounded-full px-3.5 py-1.5 text-[13px] transition-colors ${
                active ? "bg-ink text-paper" : "bg-mist text-muted hover:text-ink"
              }`}
            >
              {FILTER_LABEL[f]} <span className="tabular-nums opacity-70">{count}</span>
            </button>
          );
        })}
      </div>

      <div className="mt-8 grid gap-10 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:gap-14">
        <div>
          <ol data-testid="need-list" className="divide-y divide-line border-y border-line">
            {list.map((n) => {
              const active = n.need_id === selected?.need_id;
              return (
                <li key={n.need_id}>
                  <button
                    type="button"
                    aria-pressed={active}
                    onClick={() => {
                      setSelectedId(n.need_id);
                      if (!window.matchMedia("(min-width: 1024px)").matches) {
                        requestAnimationFrame(() =>
                          document.querySelector('[data-testid="need-detail"]')?.scrollIntoView({ behavior: "smooth", block: "start" }),
                        );
                      }
                    }}
                    className={`grid w-full grid-cols-[3.25rem_minmax(0,1fr)] items-start gap-3 px-3 py-3.5 text-left transition-colors ${
                      active ? "bg-mist" : "hover:bg-mist/60"
                    }`}
                  >
                    <span className="pt-0.5">
                      <span className="block text-sm font-medium tabular-nums">{n.records}</span>
                      <span aria-hidden className="mt-1.5 block h-1 rounded-full bg-line">
                        <span className="block h-1 rounded-full bg-ink/70" style={{ width: `${Math.max(6, (100 * n.records) / max)}%` }} />
                      </span>
                    </span>
                    <span className="min-w-0">
                      <span className="block text-[14px] leading-snug">{n.question}</span>
                      <span className="mt-1 flex items-center gap-1.5 text-xs text-muted">
                        <span aria-hidden className={`h-2 w-2 rounded-full ${SWATCH[n.coverage]}`} />
                        {n.coverage_label} · {intentLabel(n.intent)}
                      </span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
          {shown.length > PAGE && (
            <button type="button" onClick={() => setShowAll((v) => !v)} className="mt-4 text-[13px] text-muted transition-colors hover:text-ink">
              {showAll ? "Show fewer" : `Show all ${shown.length}`}
            </button>
          )}
        </div>
        {selected && <NeedDetail need={selected} definition={data.coverage_definitions.find((d) => d.key === selected.coverage)?.meaning} />}
      </div>
    </section>
  );
}

function NeedDetail({ need, definition }: { need: Need; definition?: string }) {
  const parts = need.components;
  return (
    <article data-testid="need-detail" data-need={need.need_id} aria-live="polite" className="scroll-mt-20 self-start rounded-frame bg-mist p-6 sm:p-8 lg:sticky lg:top-24">
      <p className="flex items-center gap-2 text-[13px] text-muted">
        <span aria-hidden className={`h-2.5 w-2.5 rounded-full ${SWATCH[need.coverage]}`} />
        {need.coverage_label}
      </p>
      <h3 className="mt-3 text-xl font-semibold leading-snug tracking-[-0.02em] text-balance">{need.question}</h3>
      {definition && <p className="mt-2 text-sm text-muted">{definition}</p>}

      <dl className="mt-6 grid grid-cols-3 gap-4 border-y border-line py-4 text-sm">
        <div>
          <dt className="text-xs text-muted">Asked</dt>
          <dd className="mt-0.5 font-medium tabular-nums">{need.records} times</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Sessions</dt>
          <dd className="mt-0.5 font-medium tabular-nums">{need.sessions}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted">Reference intent</dt>
          <dd className="mt-0.5 font-medium">{intentLabel(need.intent)}</dd>
        </div>
      </dl>

      <Block title="Equipment">
        {parts.length === 0 && need.systems.length === 0 ? (
          <p className="text-sm text-muted">No equipment in the dataset matches this question.</p>
        ) : (
          <ul className="space-y-1.5 text-sm">
            {need.systems.map((s) => (
              <li key={s.id}>
                <EntityLink id={s.id} /> <span className="text-muted">{s.label}</span>
              </li>
            ))}
            {parts.map((p) => (
              <li key={p.id} className="pl-4">
                <span aria-hidden className="mr-1.5 text-faint">└</span>
                <EntityLink id={p.id} /> <span className="text-muted">{p.label}</span>
              </li>
            ))}
          </ul>
        )}
      </Block>

      {need.records_named.length > 0 && (
        <Block title="Records named in the question">
          <ul className="flex flex-wrap gap-x-4 gap-y-1.5 text-sm">
            {need.records_named.map((r) => (
              <li key={r.id}>
                <EntityLink id={r.id} /> <span className="text-muted">{r.label}</span>
              </li>
            ))}
          </ul>
        </Block>
      )}

      <Block title="Documents linked to this equipment">
        {need.documents.length === 0 ? (
          <p className="text-sm text-muted">
            {parts.length ? "None. No article or procedure in the dataset is about this part." : "Not applicable: the question is not about a part."}
          </p>
        ) : (
          <ul className="space-y-2 text-sm">
            {need.documents.map((d) => (
              <li key={d.id} className="flex flex-wrap items-baseline gap-x-2">
                <EntityLink id={d.id} />
                <span className="text-muted">{d.label}</span>
                {!d.current && (
                  <span className="text-xs text-amber-800">superseded{d.superseded_by.length ? ` by ${d.superseded_by.join(", ")}` : ""}</span>
                )}
              </li>
            ))}
          </ul>
        )}
      </Block>

      <Block title={`Wordings (${need.wordings.length})`}>
        <ul className="space-y-1.5 text-sm">
          {need.wordings.slice(0, 5).map((w) => (
            <li key={w.text} className="flex gap-3">
              <span className="w-6 shrink-0 text-right tabular-nums text-faint">{w.records}</span>
              <span>{w.text}</span>
            </li>
          ))}
        </ul>
        {need.wordings.length > 5 && <p className="mt-1.5 pl-9 text-xs text-faint">and {need.wordings.length - 5} more</p>}
      </Block>

      {DATA_MODE === "live" && (
        <Link
          href={`/agent?q=${encodeURIComponent(need.question)}`}
          className="mt-7 inline-flex items-center gap-1.5 text-sm font-medium transition-colors hover:text-accent-700"
        >
          Ask this question <span aria-hidden>→</span>
        </Link>
      )}
    </article>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="mt-6">
      <h4 className="mb-2 text-xs font-medium uppercase tracking-[0.06em] text-faint">{title}</h4>
      {children}
    </div>
  );
}

function EntityLink({ id }: { id: string }) {
  const cls = classForId(id);
  if (!cls) return <span className="font-mono text-[0.9em]">{id}</span>;
  return (
    <Link href={`/entity/${cls}/${id}`} className="font-mono text-[0.9em] underline decoration-line-strong underline-offset-4 transition-colors hover:decoration-ink">
      {id}
    </Link>
  );
}

// --- Reference intents -------------------------------------------------------------------------

function Intents({ data }: { data: Insights }) {
  const max = data.intents[0]?.records ?? 1;
  return (
    <section aria-labelledby="intents-title">
      <SectionHeading
        id="intents-title"
        title="What kind of answer people want"
        description="Demand by reference intent. These twelve categories are predefined (intents-v1) and assigned by rule when the corpus was generated; they are not discovered from the data."
      />
      <ul data-testid="intent-bars" className="mt-8 space-y-3">
        {data.intents.map((i) => (
          <li key={i.intent_id} className="grid grid-cols-[10rem_minmax(0,1fr)_5.5rem] items-center gap-4 text-sm sm:grid-cols-[12rem_minmax(0,1fr)_7rem]">
            <span className="truncate">{intentLabel(i.name)}</span>
            <span aria-hidden className="h-2 rounded-full bg-mist">
              <span className="block h-2 rounded-full bg-ink/75" style={{ width: `${(100 * i.records) / max}%` }} />
            </span>
            <span className="text-right tabular-nums text-muted">
              {i.records} <span className="text-faint">· {i.needs} needs</span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

// --- Discovered clusters -----------------------------------------------------------------------

function Clusters({ clusters }: { clusters: NonNullable<Insights["clusters"]> }) {
  const [all, setAll] = useState(false);
  const list = all ? clusters.clusters : clusters.clusters.slice(0, 6);
  return (
    <section aria-labelledby="clusters-title">
      <SectionHeading
        id="clusters-title"
        title="Groups found from the wording"
        description={`The ${clusters.texts} distinct wordings, embedded locally (${clusters.embedder.model}) and clustered by meaning with no labels as input: ${clusters.count} groups, ${clusters.singletons} of them single questions. Agreement with the reference intents afterwards: adjusted Rand index ${clusters.adjusted_rand_vs_reference_intents.toFixed(2)} (1 is identical, 0 is chance).`}
      />
      <ol data-testid="cluster-list" className="mt-8 grid gap-px overflow-hidden rounded-frame bg-line ring-1 ring-line md:grid-cols-2">
        {list.map((c) => (
          <li key={c.cluster} className="bg-paper p-6">
            <p className="flex items-baseline justify-between gap-4 text-[13px] text-muted">
              <span className="tabular-nums">
                {c.records} records · {c.texts} {c.texts === 1 ? "wording" : "wordings"}
              </span>
              <span>
                mostly {intentLabel(c.reference_intent.name)} ({pct(c.reference_intent.share * 100, 100)})
              </span>
            </p>
            <p className="mt-3 text-[15px] font-medium leading-snug">{c.medoid}</p>
            {c.examples.filter((e) => e !== c.medoid).length > 0 && (
              <ul className="mt-3 space-y-1 text-[13px] text-muted">
                {c.examples
                  .filter((e) => e !== c.medoid)
                  .slice(0, 2)
                  .map((e) => (
                    <li key={e} className="truncate">
                      {e}
                    </li>
                  ))}
              </ul>
            )}
          </li>
        ))}
      </ol>
      <div className="mt-4 flex flex-wrap items-baseline justify-between gap-3 text-[13px]">
        <button type="button" onClick={() => setAll((v) => !v)} className="text-muted transition-colors hover:text-ink">
          {all ? "Show fewer" : `Show all ${clusters.count}`}
        </button>
        <span className="text-faint">
          Average linkage, cosine similarity at least {clusters.method.min_average_similarity}. The first line is the most
          central wording of each group.
        </span>
      </div>
    </section>
  );
}
