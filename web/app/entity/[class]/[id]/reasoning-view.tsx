"use client";

import { useState, type ReactNode } from "react";

import { TripleView } from "@/components/term";
import type { InferredFact, Reasoning, Triple } from "@/lib/api";
import { factSentence, RULES, ruleLabel } from "@/lib/rdf";

const RULE_ORDER = ["R1", "R2", "R3"];

/** Stated facts and inferred facts, side by side. */
export function ReasoningView({ reasoning, labels }: { reasoning: Reasoning; labels?: ReadonlyMap<string, string> }) {
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <AssertedPanel facts={reasoning.asserted} />
      <InferredPanel facts={reasoning.inferred} labels={labels} />
    </div>
  );
}

function PanelHeader({ title, count, note, action }: { title: string; count: number; note?: string; action?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-3 pb-5">
      <div>
        <h3 className="flex items-baseline gap-2 text-[15px] font-medium">
          {title} <span className="text-muted tabular-nums">· {count}</span>
        </h3>
        {note && <p className="mt-1 text-[13px] text-muted">{note}</p>}
      </div>
      {action}
    </header>
  );
}

function AssertedPanel({ facts }: { facts: Triple[] }) {
  return (
    <section data-testid="asserted-panel" className="rounded-frame p-6 ring-1 ring-line sm:p-7">
      <PanelHeader title="Stated" count={facts.length} note="Written in the data." />
      {facts.length === 0 ? (
        <p className="text-sm text-muted">No stated facts.</p>
      ) : (
        <ul className="divide-y divide-line border-t border-line">
          {facts.map((t) => (
            <li key={`${t.s} ${t.p} ${t.o}`} className="py-2.5">
              <TripleView {...t} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function InferredPanel({ facts, labels }: { facts: InferredFact[]; labels?: ReadonlyMap<string, string> }) {
  const ordered = [...facts].sort((a, b) => RULE_ORDER.indexOf(a.rule) - RULE_ORDER.indexOf(b.rule));
  // Which proofs are open, by index. One state drives every <details>, so
  // "Show all proofs" and the per-fact toggles always agree.
  const [open, setOpen] = useState<ReadonlySet<number>>(new Set());
  const allOpen = ordered.length > 0 && open.size === ordered.length;
  const counts = RULE_ORDER.map((r) => [r, ordered.filter((f) => f.rule === r).length] as const).filter(([, n]) => n);

  const setOne = (index: number, isOpen: boolean) =>
    setOpen((prev) => {
      if (prev.has(index) === isOpen) return prev;
      const next = new Set(prev);
      if (isOpen) next.add(index);
      else next.delete(index);
      return next;
    });

  return (
    <section data-testid="inferred-panel" className="rounded-frame bg-mist p-6 sm:p-7">
      <PanelHeader
        title="Inferred"
        count={ordered.length}
        note={counts.length > 0 ? counts.map(([rule, n]) => `${ruleLabel(rule)} ${n}`).join(", ") : "Derived by the reasoner."}
        action={
          ordered.length > 0 && (
            <button
              type="button"
              data-testid="toggle-all-proofs"
              aria-pressed={allOpen}
              onClick={() => setOpen(allOpen ? new Set() : new Set(ordered.map((_, i) => i)))}
              className="rounded-control bg-paper px-3.5 py-1.5 text-[13px] font-medium ring-1 ring-line transition hover:ring-line-strong"
            >
              {allOpen ? "Hide all proofs" : "Show all proofs"}
            </button>
          )
        }
      />
      {ordered.length === 0 ? (
        <p className="text-sm text-muted">Nothing inferred for this record.</p>
      ) : (
        <ul className="space-y-2">
          {ordered.map((fact, i) => (
            <li key={`${fact.rule} ${fact.triple.s} ${fact.triple.p} ${fact.triple.o}`}>
              <InferredFactView fact={fact} labels={labels} open={open.has(i)} onOpenChange={(isOpen) => setOne(i, isOpen)} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function InferredFactView({
  fact,
  labels,
  open,
  onOpenChange,
}: {
  fact: InferredFact;
  labels?: ReadonlyMap<string, string>;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <div data-testid="inferred-fact" className="rounded-panel border border-line bg-paper px-4 py-3">
      {/* Conclusion and rule label are always visible. */}
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <p className="text-[15px] leading-snug">{factSentence(fact.triple, labels)}</p>
          <TripleView {...fact.triple} />
        </div>
        <span
          data-testid="rule-label"
          title={RULES[fact.rule]?.explains}
          className="shrink-0 rounded-md bg-accent-50 px-2 py-0.5 font-mono text-[11px] text-accent-700"
        >
          {ruleLabel(fact.rule)}
        </span>
      </div>
      {/* The proof stays collapsed until asked for. */}
      <details data-testid="proof" open={open} onToggle={(e) => onOpenChange(e.currentTarget.open)} className="group mt-1">
        <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-[13px] text-muted transition-colors hover:text-ink [&::-webkit-details-marker]:hidden">
          <span aria-hidden className="inline-block transition-transform duration-200 group-open:rotate-90">›</span>
          <span className="group-open:hidden">Show proof</span>
          <span className="hidden group-open:inline">Hide proof</span>
        </summary>
        <div className="mt-3 space-y-4 border-l border-accent-300 pb-1 pl-4">
          {RULES[fact.rule] && <p className="text-[13px] text-muted">{RULES[fact.rule].explains}</p>}
          <ProofList title="Because the data says" triples={fact.from} />
          <ProofList title="And the ontology says" triples={fact.axioms} empty="No axiom needed by this rule." />
        </div>
      </details>
    </div>
  );
}

function ProofList({ title, triples, empty }: { title: string; triples: Triple[]; empty?: string }) {
  return (
    <div>
      <p className="text-xs text-faint">{title}</p>
      {triples.length === 0 ? (
        <p className="mt-1 text-[13px] text-muted">{empty ?? "None."}</p>
      ) : (
        <ul className="mt-1 space-y-0.5">
          {triples.map((t) => (
            <li key={`${t.s} ${t.p} ${t.o}`}>
              <TripleView {...t} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
