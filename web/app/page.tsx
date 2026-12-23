import Link from "next/link";
import type { ReactNode } from "react";

import { ArrowLink, PrimaryLink, SecondaryLink } from "@/components/buttons";
import { Container } from "@/components/container";
import { EntityGraph } from "@/components/entity-graph";
import { GraphLegend } from "@/components/graph-legend";
import { TripleView } from "@/components/term";
import type { AgentAnswer, ClassName, EntityDetail, InferredFact, Reasoning } from "@/lib/api";
import { CLASS_INFO } from "@/lib/classes";
import { labelMap, neighborsFrom } from "@/lib/graph";
import { RULES } from "@/lib/rdf";
import { SITE } from "@/lib/site";
// The landing page shows real records, read at build time from the same
// snapshot the static site serves (generated from the seed-42 data).
import agentExamples from "@/public/snapshot/agent-examples.json";
import sys005 from "@/public/snapshot/entity/ProductSystem/SYS-005.json";
import manifest from "@/public/snapshot/manifest.json";
import sys005Reasoning from "@/public/snapshot/reason/ProductSystem/SYS-005.json";
import searchIndex from "@/public/snapshot/search-index.json";

const entity = sys005 as unknown as EntityDetail;
const reasoning = sys005Reasoning as unknown as Reasoning;
const HERO_INFERRED = "SITE-001";
const proof = reasoning.inferred.find(
  (f) => f.triple.s === "id:HospitalSite/SITE-001" && f.triple.p === "med:hostsSystem",
) as InferredFact;
const run = agentExamples.runs[0] as { question: string; result: AgentAnswer };
const entityTotal = Object.values(manifest.entities).reduce((a, b) => a + b, 0);
const fmt = (n: number) => n.toLocaleString("en-US");
const delay = (s: number) => ({ ["--delay" as string]: `${s}s` });

export default function Home() {
  return (
    <main>
      <Hero />
      <Pillars />
      <Numbers />
      <Closing />
    </main>
  );
}

function Hero() {
  return (
    <section className="overflow-hidden">
      <Container className="pt-20 text-center sm:pt-28">
        <h1 className="rise mx-auto max-w-4xl text-[2.75rem] font-semibold leading-[1.02] tracking-[-0.045em] text-balance sm:text-7xl">
          Field-service knowledge,
          <br />
          <span className="text-muted">with the proof attached.</span>
        </h1>
        <p className="rise mx-auto mt-7 max-w-xl text-lg leading-relaxed text-muted sm:text-xl" style={delay(0.08)}>
          {SITE.name} links every site, system, part and incident into one graph, works out what follows, and answers
          only from what it can show.
        </p>
        <div className="rise mt-10 flex flex-wrap justify-center gap-3" style={delay(0.16)}>
          <PrimaryLink href="/explore">Explore the graph</PrimaryLink>
          <SecondaryLink href="/agent">Ask the agent</SecondaryLink>
        </div>
      </Container>

      <Container className="mt-16 sm:mt-24">
        <div
          data-testid="hero-graph"
          className="rise rounded-[28px] border border-line bg-paper p-3 shadow-[0_30px_80px_-40px_rgba(11,12,12,0.25)] sm:p-4"
          style={delay(0.22)}
        >
          <div className="flex flex-wrap items-center justify-between gap-3 px-3 pb-3 pt-1 text-[13px] sm:px-4">
            <p>
              <span className="font-mono">SYS-005</span>
              <span className="text-muted"> · {entity.entity.model_name as string}</span>
            </p>
            <GraphLegend />
          </div>
          <div className="rounded-[20px] bg-mist px-2 py-8 sm:px-6 sm:py-10">
            <EntityGraph
              center={{ id: "SYS-005", class: "ProductSystem", label: "Ventilator" }}
              neighbors={neighborsFrom(reasoning.entity, entity.relationships, [], labelMap(searchIndex))}
              highlight={HERO_INFERRED}
              highlightPredicate="med:hostsSystem"
              animate
            />
          </div>
        </div>
        <p className="mx-auto mt-6 max-w-lg text-center text-sm leading-relaxed text-muted">
          One ventilator and everything it touches. The dashed line is a fact nobody wrote down: the reasoner derived
          it, and can show why.{" "}
          <Link
            href="/entity/ProductSystem/SYS-005"
            className="text-ink underline decoration-line-strong underline-offset-4 transition hover:decoration-ink"
          >
            Open this record
          </Link>
        </p>
      </Container>
    </section>
  );
}

function Pillars() {
  return (
    <section aria-label="What it does" className="mt-32 space-y-32 sm:mt-44 sm:space-y-44">
      <Pillar
        title="Every record, connected."
        body={`Nine kinds of record, ${fmt(entityTotal)} entities, linked the way field work actually flows.`}
        href="/explore"
        cta="Explore the graph"
        visual={<TypesVisual />}
      />
      <Pillar
        title="Inferences you can audit."
        body="Three rules, applied once. Every new fact carries the facts and the axiom it came from."
        href="/entity/ProductSystem/SYS-005"
        cta="See a proof"
        visual={<ProofVisual />}
        flip
      />
      <Pillar
        title="Answers that cite their sources."
        body="A local model answers through read-only tools. If it names anything no tool returned, the answer is withheld."
        href="/agent"
        cta="Ask the agent"
        visual={<AgentVisual />}
      />
    </section>
  );
}

function Pillar({
  title,
  body,
  href,
  cta,
  visual,
  flip = false,
}: {
  title: string;
  body: string;
  href: string;
  cta: string;
  visual: ReactNode;
  flip?: boolean;
}) {
  return (
    <Container className={`reveal grid items-center gap-12 lg:gap-20 ${flip ? "lg:grid-cols-[7fr_5fr]" : "lg:grid-cols-[5fr_7fr]"}`}>
      <div className={`max-w-md ${flip ? "lg:order-2" : ""}`}>
        <h2 className="text-4xl font-semibold leading-[1.05] tracking-[-0.035em] text-balance sm:text-5xl">{title}</h2>
        <p className="mt-5 text-lg leading-relaxed text-muted">{body}</p>
        <div className="mt-8">
          <ArrowLink href={href}>{cta}</ArrowLink>
        </div>
      </div>
      <div className={flip ? "lg:order-1" : ""}>{visual}</div>
    </Container>
  );
}

function Frame({ children }: { children: ReactNode }) {
  return <div className="rounded-[24px] bg-mist p-3 sm:p-4">{children}</div>;
}

function TypesVisual() {
  const types = Object.entries(manifest.entities) as [ClassName, number][];
  return (
    <Frame>
      <ul className="grid grid-cols-2 gap-px overflow-hidden rounded-[16px] bg-line sm:grid-cols-3">
        {types.map(([name, count]) => (
          <li key={name} className="bg-paper">
            <Link href={`/entities/${name}`} className="block px-5 py-6 transition-colors hover:bg-mist/60">
              <span className="block text-3xl font-semibold tracking-[-0.03em] tabular-nums">{count}</span>
              <span className="mt-1 block text-sm text-muted">{CLASS_INFO[name].title}</span>
            </Link>
          </li>
        ))}
      </ul>
    </Frame>
  );
}

function ProofVisual() {
  return (
    <Frame>
      <div className="rounded-[16px] bg-paper p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="rounded-full bg-accent-50 px-2.5 py-1 font-mono text-[11px] text-accent-700">
            inferred · {proof.rule} {RULES[proof.rule].name}
          </span>
          <span className="text-xs text-faint">1 of {reasoning.inferred.length} for SYS-005</span>
        </div>
        <div className="mt-6">
          <TripleView {...proof.triple} size="lg" />
        </div>
        <div className="mt-8 grid gap-6 border-t border-line pt-6 sm:grid-cols-2">
          <ProofPart label="Because the data says">
            {proof.from.map((t) => (
              <TripleView key={`${t.s}${t.p}${t.o}`} {...t} />
            ))}
          </ProofPart>
          <ProofPart label="And the ontology says">
            {proof.axioms.map((t) => (
              <TripleView key={`${t.s}${t.p}${t.o}`} {...t} />
            ))}
          </ProofPart>
        </div>
      </div>
    </Frame>
  );
}

function ProofPart({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <p className="text-xs text-muted">{label}</p>
      <div className="mt-2 space-y-1">{children}</div>
    </div>
  );
}

function AgentVisual() {
  const step = run.result.trace[0];
  const args = typeof step.args === "string" ? step.args : Object.values(step.args).join(", ");
  return (
    <Frame>
      <div className="space-y-3">
        <p className="ml-auto w-fit max-w-[85%] rounded-[18px] rounded-br-md bg-ink px-4 py-2.5 text-[15px] text-paper">
          {run.question}
        </p>
        <div className="rounded-[16px] bg-paper p-6 sm:p-7">
          <p className="text-lg leading-relaxed tracking-[-0.01em]">{run.result.answer}</p>
          <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line pt-5 text-[13px]">
            <GroundedMark />
            <span className="break-all font-mono text-muted">
              {step.tool}({args})
            </span>
          </div>
        </div>
        <p className="px-1 text-xs text-faint">Recorded from the local agent ({agentExamples.model}).</p>
      </div>
    </Frame>
  );
}

function GroundedMark() {
  return (
    <span className="flex items-center gap-1.5 text-accent-700">
      <svg aria-hidden viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M3 8.5l3 3 7-7" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      Grounded
    </span>
  );
}

function Numbers() {
  const stats = [
    { value: fmt(manifest.graph.asserted), label: "Facts stated in the data" },
    { value: fmt(manifest.graph.inferred), label: "Facts inferred, each with its proof" },
    { value: "3", label: "Rules, small enough to explain" },
    { value: "0", label: "Write paths. Read-only by design" },
  ];
  return (
    <section aria-label="In numbers" className="mt-32 sm:mt-44">
      <Container className="reveal">
        <dl className="grid grid-cols-2 gap-y-12 border-t border-line pt-14 lg:grid-cols-4">
          {stats.map((s) => (
            <div key={s.label} className="flex flex-col pr-6">
              <dt className="order-2 mt-3 max-w-[15rem] text-sm leading-relaxed text-muted">{s.label}</dt>
              <dd className="order-1 text-5xl font-semibold tracking-[-0.04em] tabular-nums sm:text-6xl">{s.value}</dd>
            </div>
          ))}
        </dl>
      </Container>
    </section>
  );
}

function Closing() {
  return (
    <section className="mt-32 sm:mt-44">
      <Container className="reveal text-center">
        <h2 className="mx-auto max-w-2xl text-4xl font-semibold leading-[1.05] tracking-[-0.035em] text-balance sm:text-5xl">
          Follow one record from data to proof.
        </h2>
        <div className="mt-10 flex flex-wrap justify-center gap-3">
          <PrimaryLink href="/entity/ProductSystem/SYS-005">Open SYS-005</PrimaryLink>
          <SecondaryLink href="/about">How it works</SecondaryLink>
        </div>
      </Container>
    </section>
  );
}
