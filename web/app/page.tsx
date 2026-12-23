import Link from "next/link";
import type { ReactNode } from "react";

import { ArrowLink, PrimaryLink, SecondaryLink } from "@/components/buttons";
import { Architecture as SystemDiagram } from "@/components/architecture";
import { Container } from "@/components/container";
import { LinkedIds } from "@/components/linked-ids";
import { ReasoningDemo } from "@/components/reasoning-demo";
import type { ClassName } from "@/lib/api";
import { DEMO, DEMO_RUN, TOTALS } from "@/lib/demo";
import { parseTerm, predicateText, RULES } from "@/lib/rdf";
import searchIndex from "@/public/snapshot/search-index.json";

const fmt = (n: number) => n.toLocaleString("en-US");
const CLASS_OF = new Map(searchIndex.map((r) => [r.id, r.class as ClassName]));
const LABEL_OF = new Map(searchIndex.map((r) => [r.id, r.label]));

export default function Home() {
  return (
    <main>
      <Hero />
      <AgentSection />
      <Scale />
      <Architecture />
      <Paths />
    </main>
  );
}

function Hero() {
  return (
    <section aria-labelledby="hero-title">
      <Container className="pt-12 text-center sm:pt-16">
        <h1
          id="hero-title"
          className="rise mx-auto max-w-3xl text-[2.5rem] font-semibold leading-[1.04] tracking-[-0.04em] text-balance sm:text-[4rem]"
        >
          Knowledge that shows its work.
        </h1>
        <p className="rise mx-auto mt-5 max-w-[40rem] text-lg leading-relaxed text-muted text-pretty" style={delay(0.06)}>
          MedGraph connects field-service records into a knowledge graph, derives new facts with explicit rules, and
          answers questions only from what it can prove.
        </p>
        <div className="rise mt-8 flex flex-wrap justify-center gap-3" style={delay(0.12)}>
          <PrimaryLink href="/explore">Explore the graph</PrimaryLink>
          <SecondaryLink href="/about">How it works</SecondaryLink>
        </div>
      </Container>
      <Container className="rise mt-12 sm:mt-14">
        <ReasoningDemo demo={DEMO} />
        <p className="mt-4 text-center text-[13px] text-faint">
          Real records from the synthetic dataset. Select a record to open it.
        </p>
      </Container>
    </section>
  );
}

function delay(s: number) {
  return { ["--delay" as string]: `${s}s` };
}

// --- The agent, answering about the same chain --------------------------------

type EvidenceRow = { fact: string; source: "asserted" | "inferred"; rule?: string; from?: string[] };

function AgentSection() {
  const step = DEMO_RUN.result.trace[0];
  const evidence = ((step.result?.outgoing ?? []) as EvidenceRow[]).map((row) => {
    const [s, p, o] = row.fact.split(" ");
    return { ...row, s, p, o };
  });
  const args = typeof step.args === "string" ? step.args : Object.values(step.args).join(", ");

  return (
    <section aria-labelledby="agent-title" className="mt-32 sm:mt-44">
      <Container className="grid gap-12 lg:grid-cols-[5fr_7fr] lg:gap-20">
        <div className="max-w-md lg:pt-6">
          <h2 id="agent-title" className="text-4xl font-semibold leading-[1.06] tracking-[-0.035em] text-balance sm:text-5xl">
            Ask a question. Follow the evidence.
          </h2>
          <p className="mt-5 text-lg leading-relaxed text-muted">
            The agent reaches the graph only through five read-only tools. If its answer names a record that no tool
            returned, the answer is withheld.
          </p>
          <div className="mt-8">
            <ArrowLink href="/agent">Ask the graph</ArrowLink>
          </div>
        </div>

        <figure data-testid="landing-agent" className="rounded-frame bg-mist p-2 sm:p-3">
          <div className="rounded-panel border border-line bg-paper">
            <div className="border-b border-line px-5 py-4 sm:px-7">
              <p className="text-[12px] text-faint">Question</p>
              <p className="mt-1 text-lg tracking-[-0.01em]">{DEMO_RUN.question}</p>
            </div>
            <div className="px-5 py-5 sm:px-7">
              <p className="text-[12px] text-faint">Answer</p>
              <p className="mt-1 text-xl leading-relaxed tracking-[-0.015em]">
                <LinkedIds text={DEMO_RUN.result.answer} />
              </p>
            </div>
            <div className="border-t border-line px-5 py-5 sm:px-7">
              <p className="text-[12px] text-faint">
                Evidence from <span className="font-mono">{step.tool}</span>
              </p>
              <ul className="mt-3 space-y-3">
                {evidence.map((row) => (
                  <li
                    key={row.fact}
                    className={`border-l-2 pl-4 ${row.source === "inferred" ? "border-dashed border-accent-500" : "border-ink"}`}
                  >
                    <p className="text-[15px]">
                      {LABEL_OF.get(idPart(row.s))} {predicateText(row.p)} <EntityLink id={idPart(row.o)} />
                    </p>
                    {row.source === "inferred" ? (
                      <p className="mt-0.5 text-[12px] text-accent-700">
                        Inferred by {row.rule} · {RULES[row.rule ?? ""]?.name}, from {row.from?.length} stated facts. The
                        chain shown above.
                      </p>
                    ) : (
                      <p className="mt-0.5 text-[12px] text-faint">Stated in the data</p>
                    )}
                  </li>
                ))}
              </ul>
              <p className="mt-4 break-all font-mono text-[12px] text-faint">
                {step.tool}({args})
              </p>
            </div>
          </div>
          <figcaption className="px-2 pb-1 pt-3 text-[12px] text-faint">
            Recorded run of the local agent ({DEMO_RUN.model}, {DEMO_RUN.recordedOn}). Not a live call.
          </figcaption>
        </figure>
      </Container>
    </section>
  );
}

function idPart(curie: string): string {
  const term = parseTerm(curie);
  return term.kind === "entity" ? term.id : curie;
}

function EntityLink({ id }: { id: string }) {
  const cls = CLASS_OF.get(id);
  const label = LABEL_OF.get(id);
  if (!cls) return <span className="font-mono">{id}</span>;
  return (
    <Link
      href={`/entity/${cls}/${id}`}
      title={id}
      className="underline decoration-line-strong underline-offset-4 transition-colors hover:decoration-ink"
    >
      {label ? label.charAt(0).toLowerCase() + label.slice(1) : id}
    </Link>
  );
}

// --- Scale, said once -----------------------------------------------------------

function Scale() {
  const rules = [
    { id: "R1", what: "by following chains", n: TOTALS.byRule.R1 },
    { id: "R2", what: "from inverse relationships", n: TOTALS.byRule.R2 },
    { id: "R3", what: "from the class hierarchy", n: TOTALS.byRule.R3 },
  ];
  return (
    <section aria-labelledby="scale-title" className="mt-32 sm:mt-44">
      <Container>
        <div className="border-t border-line pt-14 sm:pt-20">
          <h2 id="scale-title" className="max-w-4xl text-3xl font-semibold leading-[1.15] tracking-[-0.03em] text-balance sm:text-[2.75rem]">
            {fmt(TOTALS.asserted)} facts were stated. The reasoner derived{" "}
            <span className="text-accent-700">{fmt(TOTALS.inferred)} more</span>, and kept a proof for every one.
          </h2>
          <dl className="mt-12 grid gap-8 sm:grid-cols-3">
            {rules.map((r) => (
              <div key={r.id} className="border-l border-line pl-5">
                <dt className="text-[13px] text-muted">
                  <span className="font-mono text-faint">{r.id}</span> {r.what}
                </dt>
                <dd className="mt-1 text-3xl font-semibold tracking-[-0.03em] tabular-nums">{fmt(r.n)}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-10 max-w-2xl text-[15px] leading-relaxed text-muted">
            Inferred facts live in a separate graph from stated ones, so the two never blur. Counts come from the{" "}
            {fmt(TOTALS.entities)} records in the seed-42 dataset.
          </p>
        </div>
      </Container>
    </section>
  );
}

// --- Architecture ----------------------------------------------------------------

function Architecture() {
  return (
    <section aria-labelledby="arch-title" className="mt-32 sm:mt-44">
      <Container>
        <div className="flex flex-wrap items-end justify-between gap-6">
          <h2 id="arch-title" className="max-w-xl text-4xl font-semibold leading-[1.06] tracking-[-0.035em] sm:text-5xl">
            How the pieces fit.
          </h2>
          <ArrowLink href="/about">Read the details</ArrowLink>
        </div>
        <div className="mt-12">
          <SystemDiagram />
        </div>
      </Container>
    </section>
  );
}

// --- Where to go next -------------------------------------------------------------

function Paths() {
  const paths: { href: string; title: string; note: ReactNode }[] = [
    { href: "/explore", title: "Explore the relationships", note: `${fmt(TOTALS.entities)} records, ${TOTALS.kinds} kinds` },
    { href: `/entity/Part/${DEMO.records[0].id}#reasoning-heading`, title: "Inspect a proof", note: `${DEMO.records[0].name}, ${DEMO.inferredForSubject} inferences` },
    { href: "/agent", title: "Ask the graph a question", note: "Recorded runs, or live when run locally" },
  ];
  return (
    <section aria-labelledby="paths-title" className="mt-32 sm:mt-44">
      <Container>
        <h2 id="paths-title" className="sr-only">
          Start exploring
        </h2>
        <ul className="border-t border-line">
          {paths.map((p) => (
            <li key={p.href} className="border-b border-line">
              <Link
                href={p.href}
                className="group flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 py-7 transition-colors sm:py-9"
              >
                <span className="text-2xl font-semibold tracking-[-0.03em] transition-transform duration-200 group-hover:translate-x-1 sm:text-4xl">
                  {p.title}
                </span>
                <span className="flex items-center gap-4 text-[15px] text-muted">
                  {p.note}
                  <span aria-hidden className="text-faint transition-colors group-hover:text-ink">
                    →
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </Container>
    </section>
  );
}
