"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { TripleView } from "@/components/term";
import type { Demo, DemoRecord } from "@/lib/demo";
import { predicateText, RULES } from "@/lib/rdf";

/**
 * Records, then relationships, then an inference, then its proof: the core of
 * MedGraph in four steps, on three real records. It plays once when it comes
 * into view and stops at the inference; any click takes over. Every step is
 * reachable with the keyboard (arrow keys move between steps).
 */

const STAGES = ["Records", "Relationships", "Inference", "Proof"] as const;
const AUTOPLAY_MS = [1100, 1500];

export function ReasoningDemo({ demo }: { demo: Demo }) {
  const [stage, setStage] = useState(0);
  const userTookOver = useRef(false);
  const root = useRef<HTMLDivElement>(null);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);
  const uid = useId();

  const [a, b, c] = demo.records;
  const verb = predicateText(demo.stated[0].p);
  const captions = [
    `Three part records. Each one describes itself, and nothing else.`,
    `The data states two links: the ${lower(a.name)} ${verb} the ${lower(b.name)}, which ${verb} the ${lower(c.name)}.`,
    `No record says the ${lower(a.name)} ${verb} the ${lower(c.name)}. The reasoner derived it.`,
    `Two stated facts and one rule from the ontology. That is the whole proof.`,
  ];

  // Play once, the first time at least half of the demo is on screen.
  useEffect(() => {
    const el = root.current;
    if (!el) return;
    const timers: number[] = [];
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        observer.disconnect();
        let at = 0;
        AUTOPLAY_MS.forEach((ms, i) => {
          at += ms;
          timers.push(window.setTimeout(() => !userTookOver.current && setStage(i + 1), at));
        });
      },
      { threshold: 0.5 },
    );
    observer.observe(el);
    return () => {
      observer.disconnect();
      timers.forEach(clearTimeout);
    };
  }, []);

  function go(next: number, focus = false) {
    userTookOver.current = true;
    const clamped = (next + STAGES.length) % STAGES.length;
    setStage(clamped);
    if (focus) tabs.current[clamped]?.focus();
  }

  function onTabKey(e: KeyboardEvent<HTMLButtonElement>) {
    const moves: Record<string, number> = { ArrowRight: stage + 1, ArrowLeft: stage - 1, Home: 0, End: STAGES.length - 1 };
    if (e.key in moves) {
      e.preventDefault();
      go(moves[e.key], true);
    }
  }

  const show = (from: number) => stage >= from;

  return (
    <div ref={root} data-testid="reasoning-demo" data-stage={STAGES[stage].toLowerCase()} className="rounded-frame bg-mist">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-3 py-3 sm:px-5">
        <div role="tablist" aria-label="Steps" className="flex gap-1 overflow-x-auto">
          {STAGES.map((label, i) => (
            <button
              key={label}
              ref={(el) => {
                tabs.current[i] = el;
              }}
              id={`${uid}-tab-${i}`}
              role="tab"
              type="button"
              aria-selected={stage === i}
              aria-controls={`${uid}-panel`}
              tabIndex={stage === i ? 0 : -1}
              onClick={() => go(i)}
              onKeyDown={onTabKey}
              className={`flex h-9 shrink-0 items-center gap-2 rounded-control px-3 text-[13px] transition-colors duration-150 ${
                stage === i ? "bg-paper text-ink shadow-[0_0_0_1px_var(--color-line)]" : "text-muted hover:text-ink"
              }`}
            >
              <span className={`font-mono text-[11px] ${stage === i ? "text-ink" : "text-faint"}`}>{i + 1}</span>
              <span className={i === 0 || stage === i ? "" : "hidden sm:inline"}>{label}</span>
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => go(stage + 1)}
          data-testid="demo-next"
          aria-label={stage === 2 ? "Show the proof" : stage === 3 ? "Start the demo over" : "Next step"}
          className="ml-auto h-9 min-w-[7.5rem] rounded-control bg-ink px-4 text-[13px] font-medium text-paper transition-colors duration-150 hover:bg-ink/85"
        >
          {stage === 2 ? "Why is it true?" : stage === 3 ? "Start over" : "Next step"}
        </button>
      </div>

      <div id={`${uid}-panel`} role="tabpanel" aria-labelledby={`${uid}-tab-${stage}`} className="px-4 pb-6 pt-6 sm:px-8 sm:pb-7 sm:pt-7">
        {/* The chain. Desktop: left to right, the inference arcs above. Phone: top to bottom, it runs down the right. */}
        <div className="relative mr-14 md:mr-0 md:pt-24">
          <InferredArc visible={show(2)} label={verb} />
          <ol className="grid gap-14 md:grid-cols-3 md:gap-20">
            {demo.records.map((r, i) => (
              <li key={r.id} className="relative">
                <RecordCard record={r} emphasis={show(2) && i !== 1 ? "inferred" : show(1) ? "linked" : "plain"} />
                {i < 2 && <StatedLink visible={show(1)} label={verb} />}
              </li>
            ))}
          </ol>
        </div>

        <p aria-live="polite" className="mt-6 min-h-[3rem] max-w-3xl text-[15px] leading-relaxed text-ink sm:min-h-0">
          {captions[stage]}
        </p>

        <ProofPanel demo={demo} open={stage === 3} />
      </div>
    </div>
  );
}

function lower(name: string) {
  return name.charAt(0).toLowerCase() + name.slice(1);
}

function RecordCard({ record, emphasis }: { record: DemoRecord; emphasis: "plain" | "linked" | "inferred" }) {
  return (
    <Link
      href={`/entity/Part/${record.id}`}
      className={`block h-[8.25rem] rounded-panel border bg-paper p-4 transition-[border-color,box-shadow] duration-300 hover:border-ink/40 ${
        emphasis === "inferred" ? "border-accent-300" : emphasis === "linked" ? "border-line-strong" : "border-line"
      }`}
    >
      <span className="font-mono text-[12px] text-faint">{record.id}</span>
      <span className="mt-0.5 block truncate text-[17px] font-medium tracking-[-0.01em]">{record.name}</span>
      <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5 text-[13px]">
        {record.fields.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-faint">{k}</dt>
            <dd className="font-mono text-muted">{v}</dd>
          </div>
        ))}
      </dl>
    </Link>
  );
}

const FADE = "transition-[opacity,transform] duration-300 ease-out motion-reduce:transition-none";

/** A stated edge between two neighbouring cards: solid ink with an arrowhead. */
function StatedLink({ visible, label }: { visible: boolean; label: string }) {
  return (
    <div
      aria-hidden
      className={`${FADE} pointer-events-none absolute left-8 top-full flex h-14 items-center md:left-full md:top-1/2 md:h-auto md:w-20 md:-translate-y-1/2 md:flex-col md:items-stretch ${
        visible ? "opacity-100" : "opacity-0 md:-translate-x-2"
      }`}
    >
      {/* phone: vertical line + label to its right */}
      <span className="relative h-full w-px bg-ink md:hidden">
        <Arrow className="absolute -bottom-px left-1/2 -translate-x-1/2 rotate-90" />
      </span>
      <span className="ml-3 text-[12px] text-ink md:ml-0 md:pb-1.5 md:text-center">{label}</span>
      {/* desktop: horizontal line under the label */}
      <span className="relative hidden h-px bg-ink md:block">
        <Arrow className="absolute -right-px top-1/2 -translate-y-1/2" />
      </span>
    </div>
  );
}

function Arrow({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 8 8" className={`h-2 w-2 text-ink ${className}`} aria-hidden>
      <path d="M0 0 L8 4 L0 8 Z" fill="currentColor" />
    </svg>
  );
}

/** The inferred edge from the first card to the last: dashed accent, labelled as derived. */
function InferredArc({ visible, label }: { visible: boolean; label: string }) {
  return (
    <div
      aria-hidden
      className={`${FADE} pointer-events-none absolute ${visible ? "opacity-100" : "opacity-0"}
        -right-14 top-[4.125rem] bottom-[4.125rem] w-12
        md:right-[calc((100%-10rem)/6)] md:left-[calc((100%-10rem)/6)] md:top-0 md:bottom-auto md:h-24 md:w-auto`}
    >
      {/* phone: a bracket down the right side */}
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full md:hidden">
        <path d="M0 0 C 90 0, 90 100, 0 100" fill="none" stroke="var(--color-accent-500)" strokeWidth="1.75" strokeDasharray="5 4" vectorEffect="non-scaling-stroke" />
      </svg>
      {/* desktop: an arc over the middle card */}
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 hidden h-full w-full md:block">
        <path d="M0 100 C 0 8, 100 8, 100 100" fill="none" stroke="var(--color-accent-500)" strokeWidth="1.75" strokeDasharray="6 5" vectorEffect="non-scaling-stroke" />
      </svg>
      <svg viewBox="0 0 8 8" className="absolute bottom-0 left-0 h-2 w-2 -translate-x-1/2 rotate-180 text-accent-500 md:left-auto md:right-0 md:translate-x-1/2 md:rotate-90">
        <path d="M0 0 L8 4 L0 8 Z" fill="currentColor" />
      </svg>
      <span className="absolute left-1/2 top-1/2 -translate-y-1/2 -translate-x-1/2 rounded-md bg-mist px-1 py-1 text-center text-[11px] leading-tight text-accent-700 md:top-[26%] md:-translate-x-1/2 md:px-2 md:text-[12px]">
        <span className="hidden md:inline">{label} · </span>inferred
      </span>
    </div>
  );
}

function ProofPanel({ demo, open }: { demo: Demo; open: boolean }) {
  const [a, b, c] = demo.records;
  const names = new Map([a, b, c].map((r) => [r.id, r.name]));
  const verb = predicateText(demo.stated[0].p);
  const sentence = (s: string, o: string) => `${names.get(s.split("/")[1])} ${verb} ${lower(names.get(o.split("/")[1]) ?? "")}`;
  const rule = RULES[demo.inferred.rule];

  return (
    <div
      data-testid="demo-proof"
      inert={!open}
      className={`grid transition-[grid-template-rows,opacity] duration-300 ease-out motion-reduce:transition-none ${
        open ? "mt-8 grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0"
      }`}
    >
      <div className="overflow-hidden">
        <div className="grid gap-px overflow-hidden rounded-panel border border-line bg-line md:grid-cols-3">
          <ProofColumn step="Stated in the data">
            {demo.stated.map((t) => (
              <div key={`${t.s}${t.o}`}>
                <p className="text-[15px]">{sentence(t.s, t.o)}</p>
                <TripleView {...t} />
              </div>
            ))}
          </ProofColumn>
          <ProofColumn step={`Rule ${demo.inferred.rule} · ${rule?.name ?? ""}`}>
            <p className="text-[15px]">
              If A {verb} B, and B {verb} C, then A {verb} C.
            </p>
            {demo.inferred.axioms.map((t) => (
              <TripleView key={`${t.s}${t.p}${t.o}`} {...t} />
            ))}
          </ProofColumn>
          <ProofColumn step="Therefore" accent>
            <p className="text-[15px] font-medium text-accent-800">{sentence(demo.inferred.triple.s, demo.inferred.triple.o)}</p>
            <TripleView {...demo.inferred.triple} />
          </ProofColumn>
        </div>
        <p className="mt-4 text-[13px] text-muted">
          The reasoner found {demo.inferredForSubject} facts about {a.id}.{" "}
          <Link
            href={`/entity/Part/${a.id}#reasoning-heading`}
            className="text-ink underline decoration-line-strong underline-offset-4 hover:decoration-ink"
          >
            See every proof
          </Link>
        </p>
      </div>
    </div>
  );
}

function ProofColumn({ step, accent = false, children }: { step: string; accent?: boolean; children: ReactNode }) {
  return (
    <section className="space-y-3 bg-paper p-5">
      <h3 className={`text-[12px] font-medium ${accent ? "text-accent-700" : "text-faint"}`}>{step}</h3>
      <div className="space-y-3">{children}</div>
    </section>
  );
}
