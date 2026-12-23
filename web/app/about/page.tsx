import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { Container } from "@/components/container";
import { PageHeader } from "@/components/page-header";
import { SITE } from "@/lib/site";

export const metadata: Metadata = { title: "How it works" };

const LAYERS: { step: string; title: string; body: ReactNode }[] = [
  { step: "Data", title: "One seeded generator", body: "Invents the whole field-service world, then loads Snowflake and builds the graph from the same records." },
  { step: "Graph", title: "An OWL ontology", body: "Types every record and relationship. SHACL shapes check the data before anything else runs." },
  { step: "Reasoner", title: "Three rules, one pass", body: "Transitivity, inverses and subclasses. Every inferred fact keeps the facts and axioms behind it." },
  { step: "Agent", title: "A local model, checked in code", body: "Calls typed read-only tools. Any answer naming an ID no tool returned is withheld." },
];

const CHOICES: { title: string; choice: ReactNode; tradeoff: string }[] = [
  {
    title: "Synthetic, on purpose",
    choice: "Every site, engineer, system and incident was generated for this demo. None of it describes a real organization, person or device.",
    tradeoff: "The same seed always gives the same world, so results and tests reproduce. The records are plausible, not realistic.",
  },
  {
    title: "Explainable over clever",
    choice: (
      <>
        Three rules, applied once, each inference with one proof. See them on{" "}
        <Link href="/entity/ProductSystem/SYS-005" className="text-ink underline decoration-line-strong underline-offset-4 hover:decoration-ink">
          SYS-005
        </Link>
        .
      </>
    ),
    tradeoff: "A general OWL reasoner would infer more and explain less. Nothing here chains an inference into a further one.",
  },
  {
    title: "Grounded, not trusted",
    choice: (
      <>
        The{" "}
        <Link href="/agent" className="text-ink underline decoration-line-strong underline-offset-4 hover:decoration-ink">
          agent
        </Link>{" "}
        may only use read-only tools, and code checks every ID it cites against what those tools returned.
      </>
    ),
    tradeoff: "The check catches invented entities. It cannot catch a wrong statement about an entity the tools did return.",
  },
  {
    title: "Read-only by construction",
    choice: "The API reads Snowflake through a SELECT-only role with secondary roles switched off, so the database itself refuses writes.",
    tradeoff: "The graph is rebuilt in memory from the same generator rather than read back, which works because the generator is deterministic.",
  },
];

export default function AboutPage() {
  return (
    <main>
      <Container>
        <PageHeader title="How it works." description={`${SITE.name} in four layers, and the choices behind them.`} />

        <ol className="grid gap-px overflow-hidden rounded-[24px] bg-line ring-1 ring-line sm:grid-cols-2 lg:grid-cols-4">
          {LAYERS.map((layer) => (
            <li key={layer.step} className="bg-paper p-7">
              <p className="font-mono text-xs text-accent-700">{layer.step}</p>
              <h2 className="mt-10 text-lg font-medium tracking-[-0.01em]">{layer.title}</h2>
              <p className="mt-2 text-sm leading-relaxed text-muted">{layer.body}</p>
            </li>
          ))}
        </ol>

        <section aria-labelledby="choices-heading" className="mt-28">
          <h2 id="choices-heading" className="text-3xl font-semibold tracking-[-0.03em] sm:text-4xl">
            Choices, and what they cost.
          </h2>
          <dl className="mt-10 border-t border-line">
            {CHOICES.map((item) => (
              <div key={item.title} className="grid gap-3 border-b border-line py-9 md:grid-cols-[14rem_1fr_1fr] md:gap-10">
                <dt className="text-[15px] font-medium">{item.title}</dt>
                <dd className="text-[15px] leading-relaxed">{item.choice}</dd>
                <dd className="text-[15px] leading-relaxed text-muted">{item.tradeoff}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section aria-labelledby="limits-heading" className="mt-28 grid gap-6 md:grid-cols-[14rem_1fr] md:gap-10">
          <h2 id="limits-heading" className="text-[15px] font-medium">
            What it does not do
          </h2>
          <ul className="space-y-2 text-[15px] leading-relaxed text-muted">
            <li>No sign-in. It is built to run on one machine.</li>
            <li>No writes. Nothing in the interface or the agent can change the data.</li>
            <li>No memory. Each question to the agent stands alone.</li>
          </ul>
        </section>
      </Container>
    </main>
  );
}
