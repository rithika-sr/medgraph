"use client";

import { useState } from "react";

import { TripleView } from "@/components/term";
import type { InferredFact, Reasoning, Triple } from "@/lib/api";
import { RULES, ruleLabel } from "@/lib/rdf";

const RULE_ORDER = ["R1", "R2", "R3"];

/** Asserted vs inferred facts in two clearly separate panels. */
export function ReasoningView({ reasoning }: { reasoning: Reasoning }) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <AssertedPanel facts={reasoning.asserted} />
      <InferredPanel facts={reasoning.inferred} />
    </div>
  );
}

function AssertedPanel({ facts }: { facts: Triple[] }) {
  return (
    <section
      data-testid="asserted-panel"
      className="rounded-lg border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-950"
    >
      <header className="mb-3">
        <h3 className="font-semibold">Asserted <span className="font-normal text-neutral-500">· {facts.length}</span></h3>
        <p className="text-xs text-neutral-500">Facts stated directly in the data.</p>
      </header>
      {facts.length === 0 ? (
        <p className="text-sm text-neutral-500">No asserted facts.</p>
      ) : (
        <ul className="space-y-1.5">
          {facts.map((t) => (
            <li key={`${t.s} ${t.p} ${t.o}`}>
              <TripleView {...t} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function InferredPanel({ facts }: { facts: InferredFact[] }) {
  const ordered = [...facts].sort((a, b) => RULE_ORDER.indexOf(a.rule) - RULE_ORDER.indexOf(b.rule));
  // Which proofs are open, by index. One state drives every <details>, so
  // "Expand all" and the per-fact toggles always agree.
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
    <section
      data-testid="inferred-panel"
      className="rounded-lg border border-indigo-200 bg-indigo-50/60 p-4 dark:border-indigo-900 dark:bg-indigo-950/30"
    >
      <header className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold">Inferred <span className="font-normal text-neutral-500">· {ordered.length}</span></h3>
          <p className="text-xs text-neutral-500">
            Derived by the reasoner{counts.length > 0 && ": "}
            {counts.map(([rule, n]) => `${ruleLabel(rule)} ${n}`).join(", ")}
          </p>
        </div>
        {ordered.length > 0 && (
          <button
            type="button"
            data-testid="toggle-all-proofs"
            aria-pressed={allOpen}
            onClick={() => setOpen(allOpen ? new Set() : new Set(ordered.map((_, i) => i)))}
            className="rounded-md border border-indigo-300 bg-white px-3 py-1 text-xs font-medium hover:bg-indigo-100 dark:border-indigo-800 dark:bg-neutral-900 dark:hover:bg-indigo-950"
          >
            {allOpen ? "Collapse all" : "Expand all proofs"}
          </button>
        )}
      </header>
      {ordered.length === 0 ? (
        <p className="text-sm text-neutral-500">Nothing inferred for this entity.</p>
      ) : (
        <ul className="space-y-2">
          {ordered.map((fact, i) => (
            <li key={`${fact.rule} ${fact.triple.s} ${fact.triple.p} ${fact.triple.o}`}>
              <InferredFactView fact={fact} open={open.has(i)} onOpenChange={(isOpen) => setOne(i, isOpen)} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function InferredFactView({
  fact,
  open,
  onOpenChange,
}: {
  fact: InferredFact;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <div data-testid="inferred-fact" className="rounded-md border border-indigo-100 bg-white px-3 py-2 dark:border-indigo-900/60 dark:bg-neutral-950">
      {/* Conclusion and rule label are always visible. */}
      <div className="flex flex-wrap items-start justify-between gap-2">
        <TripleView {...fact.triple} />
        <span
          data-testid="rule-label"
          title={RULES[fact.rule]?.explains}
          className="shrink-0 rounded bg-indigo-100 px-1.5 py-0.5 font-mono text-xs text-indigo-800 dark:bg-indigo-900/60 dark:text-indigo-300"
        >
          {ruleLabel(fact.rule)}
        </span>
      </div>
      {/* The proof stays collapsed until asked for. */}
      <details
        data-testid="proof"
        open={open}
        onToggle={(e) => onOpenChange(e.currentTarget.open)}
        className="mt-1 group"
      >
        <summary className="cursor-pointer select-none text-xs text-indigo-700 hover:underline dark:text-indigo-400">
          <span className="group-open:hidden">Show proof</span>
          <span className="hidden group-open:inline">Hide proof</span>
        </summary>
        <div className="mt-2 space-y-2 border-l-2 border-indigo-200 pl-3 text-sm dark:border-indigo-800">
          {RULES[fact.rule] && <p className="text-xs text-neutral-500">{RULES[fact.rule].explains}</p>}
          <ProofList title="From asserted facts" triples={fact.from} />
          <ProofList title="Using ontology axioms" triples={fact.axioms} empty="No axiom needed by this rule." />
        </div>
      </details>
    </div>
  );
}

function ProofList({ title, triples, empty }: { title: string; triples: Triple[]; empty?: string }) {
  return (
    <div>
      <p className="text-xs font-medium uppercase tracking-wide text-neutral-500">{title}</p>
      {triples.length === 0 ? (
        <p className="text-xs text-neutral-500">{empty ?? "None."}</p>
      ) : (
        <ul className="mt-1 space-y-1">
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
