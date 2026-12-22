// Readable rendering of the agent's tool calls: what it asked, what came back.
import Link from "next/link";
import type { ReactNode } from "react";

import { TripleView } from "@/components/term";
import type { AgentTraceEntry } from "@/lib/api";
import { isClassName } from "@/lib/api";
import { ruleLabel } from "@/lib/rdf";

type Json = Record<string, unknown>;
type FactItem = { fact: string; source?: string; rule?: string; from?: string[] };

export function TraceView({ trace }: { trace: AgentTraceEntry[] }) {
  return (
    <section
      data-testid="agent-trace"
      className="rounded-lg border border-accent-200 bg-accent-50/60 p-4 dark:border-accent-900 dark:bg-accent-950/30"
    >
      <h2 className="font-semibold">How the agent answered</h2>
      <p className="text-xs text-neutral-500">
        {trace.length === 0
          ? "No tool calls: the agent answered without looking anything up."
          : `${trace.length} tool ${trace.length === 1 ? "call" : "calls"}, in order.`}
      </p>
      {trace.length > 0 && (
        <ol className="mt-3 space-y-3">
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
    <div className="rounded-md border border-accent-100 bg-white px-3 py-2 dark:border-accent-900/60 dark:bg-neutral-950">
      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
        <span className="text-xs text-neutral-500">{index}.</span>
        <span data-testid="trace-tool" className="font-mono text-sm font-semibold">{entry.tool}</span>
        <Args args={entry.args} />
      </div>
      <div className="mt-2 text-sm">
        {entry.error !== undefined ? (
          <p className="text-red-700 dark:text-red-400">
            Error (fed back to the model): <span className="font-mono text-xs">{entry.error}</span>
          </p>
        ) : entry.result ? (
          <ResultView tool={entry.tool} result={entry.result} />
        ) : (
          <p className="text-neutral-500">No result.</p>
        )}
      </div>
      {entry.result && (
        <details className="mt-2">
          <summary className="cursor-pointer select-none text-xs text-accent-700 hover:underline dark:text-accent-400">
            Raw result
          </summary>
          <pre className="mt-1 max-h-64 overflow-auto rounded bg-neutral-100 p-2 font-mono text-xs dark:bg-neutral-900">
            {JSON.stringify(entry.result, null, 2)}
          </pre>
        </details>
      )}
    </div>
  );
}

function Args({ args }: { args: AgentTraceEntry["args"] }) {
  if (typeof args === "string") return <code className="font-mono text-xs text-neutral-600">{args}</code>;
  return (
    <span data-testid="trace-args" className="flex flex-wrap gap-1">
      {Object.entries(args).map(([key, value]) => (
        <code
          key={key}
          className="rounded bg-neutral-100 px-1.5 py-0.5 font-mono text-xs text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300"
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
    default:
      return <p className="text-neutral-500">See the raw result below.</p>;
  }
}

function FoundBadge({ found }: { found: boolean }) {
  return (
    <span
      data-testid="found-badge"
      data-found={found}
      className={`inline-block rounded px-1.5 py-0.5 font-mono text-xs ${
        found
          ? "bg-green-100 text-green-800 dark:bg-green-950 dark:text-green-400"
          : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-400"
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
              <dt className="text-neutral-500">{key}</dt>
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
      <span className="text-neutral-500">{direction === "outgoing" ? "this →" : "← this"}</span>
      <span className="text-neutral-600 dark:text-neutral-400">{predicate}</span>
      <Link href={`/entity/${className}/${id}`} className="text-accent-700 hover:underline dark:text-accent-300">
        {className}/{id}
      </Link>
    </span>
  );
}

function RelationshipResult({ result }: { result: Json }) {
  return (
    <div className="space-y-2">
      <p className="font-mono text-xs text-neutral-500">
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
        <p className="text-xs text-neutral-500">
          No facts for: <span className="font-mono">{missing.join(", ")}</span>
        </p>
      )}
    </div>
  );
}

/** One direction of one predicate: the facts, or the tool's explicit "NO … facts" note. */
function Direction({ label, facts, note }: { label: string; facts: unknown; note?: unknown }) {
  const items = asArray(facts) as FactItem[];
  if (items.length === 0 && typeof note !== "string") return null;
  return (
    <div>
      <p className="text-xs font-medium uppercase tracking-wide text-neutral-500">{label}</p>
      {items.length === 0 ? (
        <p className="text-xs text-amber-700 dark:text-amber-400">{String(note)}</p>
      ) : (
        <ul className="mt-0.5 space-y-1">
          {items.map((item) => (
            <li key={item.fact} className="flex flex-wrap items-baseline gap-x-2">
              <FactView fact={item.fact} />
              <span className="font-mono text-xs text-neutral-500">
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
  if (rows.length === 0) return <p className="text-xs text-amber-700 dark:text-amber-400">No matches.</p>;
  return (
    <ul className="space-y-0.5">
      {rows.map((row) => (
        <li key={`${row.class}/${row.id}`} className="flex flex-wrap gap-x-3 text-xs">
          {isClassName(row.class) ? (
            <Link href={`/entity/${row.class}/${row.id}`} className="font-mono text-accent-700 hover:underline dark:text-accent-300">
              {row.id}
            </Link>
          ) : (
            <span className="font-mono">{row.id}</span>
          )}
          <span className="font-mono text-neutral-500">{row.class}</span>
          <span>{row.label}</span>
        </li>
      ))}
      {typeof truncated === "number" && <li className="text-xs text-neutral-500">…and {truncated} more</li>}
    </ul>
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="space-y-1 border-l-2 border-accent-200 pl-3 dark:border-accent-800">
      <p className="font-mono text-xs text-neutral-600 dark:text-neutral-400">{title}</p>
      {children}
    </div>
  );
}

function asArray(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}
