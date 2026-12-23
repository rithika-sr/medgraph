// Readable rendering of the agent's tool calls: what it asked, what came back.
import Link from "next/link";
import type { ReactNode } from "react";

import { LinkedIds } from "@/components/linked-ids";
import { TripleView } from "@/components/term";
import type { AgentTraceEntry } from "@/lib/api";
import { isClassName } from "@/lib/api";
import { ruleLabel } from "@/lib/rdf";

type Json = Record<string, unknown>;
type FactItem = { fact: string; source?: string; rule?: string; from?: string[] };

export function TraceView({ trace }: { trace: AgentTraceEntry[] }) {
  return (
    <section data-testid="agent-trace" className="rounded-frame bg-mist p-6 sm:p-7">
      <h2 className="text-[15px] font-medium">How it answered</h2>
      <p className="mt-1 text-[13px] text-muted">
        {trace.length === 0
          ? "No tool calls: the agent answered without looking anything up."
          : `${trace.length} tool ${trace.length === 1 ? "call" : "calls"}, in order.`}
      </p>
      {trace.length > 0 && (
        <ol className="mt-6 space-y-3">
          {trace.map((entry, i) => (
            <li key={i} data-testid="trace-step" data-tool={entry.tool}>
              <TraceStep index={i + 1} entry={entry} />
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function TraceStep({ index, entry }: { index: number; entry: AgentTraceEntry }) {
  return (
    <div className="rounded-panel bg-paper px-5 py-4 shadow-[0_1px_2px_rgba(11,12,12,0.05)]">
      <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1.5">
        <span className="text-xs tabular-nums text-faint">{index}</span>
        <span data-testid="trace-tool" className="font-mono text-sm font-medium">{entry.tool}</span>
        {entry.origin && (
          <span data-testid="trace-origin" className="text-xs text-faint">
            {entry.origin === "route" ? "by the router" : "by the model"}
            {entry.cached ? ", reused from an earlier identical call" : ""}
          </span>
        )}
        <Args args={entry.args} />
      </div>
      <div className="mt-3 text-sm">
        {entry.error !== undefined ? (
          <p className="text-red-800">
            Error (fed back to the model): <span className="font-mono text-xs">{entry.error}</span>
          </p>
        ) : entry.result ? (
          <ResultView tool={entry.tool} result={entry.result} />
        ) : (
          <p className="text-muted">No result.</p>
        )}
      </div>
      {entry.result && (
        <details className="group mt-3">
          <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-xs text-muted transition-colors hover:text-ink [&::-webkit-details-marker]:hidden">
            <span aria-hidden className="inline-block transition-transform duration-200 group-open:rotate-90">›</span>
            Raw result
          </summary>
          <pre className="mt-2 max-h-64 overflow-auto rounded-panel bg-mist p-3 font-mono text-xs leading-relaxed">
            {JSON.stringify(entry.result, null, 2)}
          </pre>
        </details>
      )}
    </div>
  );
}

function Args({ args }: { args: AgentTraceEntry["args"] }) {
  if (typeof args === "string") return <code className="font-mono text-xs text-muted">{args}</code>;
  return (
    <span data-testid="trace-args" className="flex flex-wrap gap-1">
      {Object.entries(args).map(([key, value]) => (
        <code
          key={key}
          className="rounded-md bg-mist px-2 py-0.5 font-mono text-[11.5px] text-muted"
        >
          {key}={typeof value === "string" ? value : JSON.stringify(value)}
        </code>
      ))}
    </span>
  );
}

function ResultView({ tool, result }: { tool: string; result: Json }) {
  if (result.found === false) return <FoundBadge found={false} />;
  switch (tool) {
    case "get_entity":
      return <EntityResult result={result} />;
    case "get_relationship":
      return <RelationshipResult result={result} />;
    case "reason_about":
      return <ReasoningResult result={result} />;
    case "search_entities":
      return <EntityList items={asArray(result.matches)} truncated={result.truncated} />;
    case "list_entities":
      return <EntityList items={asArray(result.entities)} truncated={result.truncated} />;
    case "search_knowledge":
      return <PassageList results={asArray(result.results)} />;
    default:
      return <p className="text-muted">See the raw result below.</p>;
  }
}

/** Ranked passages from search_knowledge. A score orders results; it is not evidence that a passage is right. */
function PassageList({ results }: { results: unknown[] }) {
  if (!results.length) return <p className="text-muted">No passage matched.</p>;
  return (
    <div>
      <ol data-testid="passages" className="space-y-1.5">
        {results.slice(0, 5).map((r, i) => {
          const doc = r as Json;
          const sections = asArray(doc.sections) as Json[];
          return (
            <li key={i} className="text-[13px]">
              <span className="font-mono">
                <LinkedIds text={String(doc.doc)} />
              </span>
              {(doc.version as Json | undefined)?.current === false && (
                <span className="ml-1.5 text-xs text-amber-800">superseded</span>
              )}
              {sections[0] && (
                <span className="text-muted">
                  {" "}
                  · {String(sections[0].section)}: {String(sections[0].text).slice(0, 140)}
                </span>
              )}
              <PassageReasons sections={sections} graph={asArray(doc.graph) as Json[]} />
            </li>
          );
        })}
      </ol>
      <p className="mt-2 text-xs text-faint">
        Order only: matched terms and graph reasons rank documents, they do not show that a passage answers the
        question.
      </p>
    </div>
  );
}

/** Why a document is in the list: shared words, graph reasons, or both. Neither is evidence. */
function PassageReasons({ sections, graph }: { sections: Json[]; graph: Json[] }) {
  const words = [...new Set(sections.flatMap((s) => asArray(s.matched_terms).map(String)))];
  return (
    <div data-testid="passage-reasons" className="mt-0.5 text-xs text-faint">
      {words.length > 0 ? `matched index terms (stemmed): ${words.slice(0, 6).join(", ")}` : "no matched terms: reached through the graph"}
      {graph.length > 0 && (
        <details className="group mt-0.5">
          <summary className="inline-flex cursor-pointer list-none items-center gap-1 transition-colors hover:text-ink [&::-webkit-details-marker]:hidden">
            <span aria-hidden className="inline-block transition-transform duration-200 group-open:rotate-90">›</span>
            graph {graph.length === 1 ? "reason" : "reasons"} for its rank
          </summary>
          <ul data-testid="graph-reasons" className="mt-1 space-y-0.5 pl-3">
            {graph.map((g, j) => (
              <li key={j}>
                {String(g.detail)}
                {asArray(g.path).length > 0 && (
                  <span className="font-mono"> · {asArray(g.path).map(String).join(" → ")}</span>
                )}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function FoundBadge({ found }: { found: boolean }) {
  return (
    <span
      data-testid="found-badge"
      data-found={found}
      className={`inline-block rounded-md px-2 py-0.5 font-mono text-[11.5px] ${
        found ? "bg-accent-50 text-accent-700" : "bg-amber-50 text-amber-800"
      }`}
    >
      found: {String(found)}
    </span>
  );
}

function EntityResult({ result }: { result: Json }) {
  const entity = (result.entity ?? {}) as Json;
  const rels = asArray(result.relationships) as string[];
  const fields = Object.entries(entity).filter(([key]) => key !== "id" && key !== "class");
  return (
    <div className="space-y-2">
      <FoundBadge found />
      {fields.length > 0 && (
        <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-0.5 text-xs">
          {fields.map(([key, value]) => (
            <div key={key} className="contents">
              <dt className="text-muted">{key}</dt>
              <dd className="font-mono break-all">{String(value)}</dd>
            </div>
          ))}
        </dl>
      )}
      {rels.length > 0 && (
        <Group title={`Relationships (${rels.length})`}>
          <ul className="space-y-0.5">
            {rels.map((rel) => (
              <li key={rel}>
                <RelationshipLine text={rel} />
              </li>
            ))}
          </ul>
        </Group>
      )}
    </div>
  );
}

/** get_entity relationships arrive as "outgoing med:partOf ProductSystem SYS-001". */
function RelationshipLine({ text }: { text: string }) {
  const [direction, predicate, className, id] = text.split(" ");
  if (!id || !isClassName(className)) return <span className="font-mono text-xs">{text}</span>;
  return (
    <span className="flex flex-wrap items-baseline gap-x-2 font-mono text-xs">
      <span className="text-faint">{direction === "outgoing" ? "this →" : "← this"}</span>
      <span className="text-muted">{predicate}</span>
      <Link href={`/entity/${className}/${id}`} className="text-ink underline decoration-line-strong underline-offset-[3px] hover:decoration-ink">
        {className}/{id}
      </Link>
    </span>
  );
}

function RelationshipResult({ result }: { result: Json }) {
  return (
    <div className="space-y-2">
      <p className="font-mono text-xs text-muted">
        {String(result.predicate)} · {String(result.direction)}
      </p>
      <Direction label="Outgoing" facts={result.outgoing} note={result.outgoing_note} />
      <Direction label="Incoming" facts={result.incoming} note={result.incoming_note} />
    </div>
  );
}

function ReasoningResult({ result }: { result: Json }) {
  const groups = (result.facts_by_predicate ?? {}) as Record<string, Json>;
  const missing = asArray(result.no_facts_for) as string[];
  return (
    <div className="space-y-2">
      {Object.entries(groups).map(([predicate, group]) => (
        <Group key={predicate} title={predicate}>
          <Direction label="Outgoing" facts={group.outgoing} />
          <Direction label="Incoming" facts={group.incoming} />
        </Group>
      ))}
      {missing.length > 0 && (
        <p className="text-xs text-muted">
          No facts for: <span className="font-mono">{missing.join(", ")}</span>
        </p>
      )}
    </div>
  );
}

/** One direction of one predicate: the facts, or the tool's explicit "NO ... facts" note. */
function Direction({ label, facts, note }: { label: string; facts: unknown; note?: unknown }) {
  const items = asArray(facts) as FactItem[];
  if (items.length === 0 && typeof note !== "string") return null;
  return (
    <div>
      <p className="text-xs text-faint">{label}</p>
      {items.length === 0 ? (
        <p className="text-xs text-amber-800">{String(note)}</p>
      ) : (
        <ul className="mt-0.5 space-y-1">
          {items.map((item) => (
            <li key={item.fact} className="flex flex-wrap items-baseline gap-x-2">
              <FactView fact={item.fact} />
              <span className={`font-mono text-[11.5px] ${item.source === "inferred" ? "text-accent-700" : "text-faint"}`}>
                {item.source === "inferred" && item.rule ? `inferred · ${ruleLabel(item.rule)}` : item.source}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Tool facts arrive as "subject predicate object" strings; the object may contain spaces. */
function FactView({ fact }: { fact: string }) {
  const [s, p, ...rest] = fact.split(" ");
  if (!p || rest.length === 0) return <span className="font-mono text-xs">{fact}</span>;
  return <TripleView s={s} p={p} o={rest.join(" ")} />;
}

function EntityList({ items, truncated }: { items: unknown[]; truncated?: unknown }) {
  const rows = items as { id: string; class: string; label: string }[];
  if (rows.length === 0) return <p className="text-xs text-amber-800">No matches.</p>;
  return (
    <ul className="space-y-0.5">
      {rows.map((row) => (
        <li key={`${row.class}/${row.id}`} className="flex flex-wrap gap-x-3 text-xs">
          {isClassName(row.class) ? (
            <Link href={`/entity/${row.class}/${row.id}`} className="font-mono text-ink underline decoration-line-strong underline-offset-[3px] hover:decoration-ink">
              {row.id}
            </Link>
          ) : (
            <span className="font-mono">{row.id}</span>
          )}
          <span className="font-mono text-muted">{row.class}</span>
          <span>{row.label}</span>
        </li>
      ))}
      {typeof truncated === "number" && <li className="text-xs text-muted">and {truncated} more</li>}
    </ul>
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="space-y-1.5 border-l border-line-strong pl-4">
      <p className="font-mono text-xs text-muted">{title}</p>
      {children}
    </div>
  );
}

function asArray(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}
