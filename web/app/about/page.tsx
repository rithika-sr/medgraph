import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { Architecture } from "@/components/architecture";
import { Container } from "@/components/container";
import { PageHeader } from "@/components/page-header";
import { TOTALS } from "@/lib/demo";

export const metadata: Metadata = { title: "How it works" };

const RULES_DETAIL: { id: string; name: string; does: string; applies: string; example: { href: string; text: string } }[] = [
  {
    id: "R1",
    name: "Transitive",
    does: "Follows a chain through a middle record.",
    applies: "depends on, supersedes",
    example: { href: "/entity/Part/PART-0004#reasoning-heading", text: "Collimator assembly depends on detector array" },
  },
  {
    id: "R2",
    name: "Inverse",
    does: "States each relationship from both ends.",
    applies: "6 inverse pairs, such as installed at and hosts system",
    example: { href: "/entity/ProductSystem/SYS-005#reasoning-heading", text: "Site SITE-001 hosts system SYS-005" },
  },
  {
    id: "R3",
    name: "Subclass",
    does: "Places a record in every class above its own.",
    applies: "the class hierarchy, such as part, equipment, business entity",
    example: { href: "/entity/FieldServiceEngineer/FSE-001#reasoning-heading", text: "Engineer FSE-001 is a person" },
  },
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
        <PageHeader
          title="How it works."
          description="Generated records become a graph, the graph is reasoned over, and every answer is checked against it."
        />

        <section aria-labelledby="system-heading">
          <h2 id="system-heading" className="sr-only">
            The system
          </h2>
          <Architecture />
        </section>

        <section aria-labelledby="rules-heading" className="mt-28">
          <h2 id="rules-heading" className="text-3xl font-semibold tracking-[-0.03em] sm:text-4xl">
            Three rules. Nothing hidden.
          </h2>
          <p className="mt-4 max-w-2xl text-[15px] leading-relaxed text-muted">
            The reasoner reads only stated facts, writes its conclusions to a separate graph, and records which facts and
            which ontology axiom produced each one.
          </p>
          <dl className="mt-10 border-t border-line">
            {RULES_DETAIL.map((rule) => (
              <div key={rule.id} className="grid gap-3 border-b border-line py-8 md:grid-cols-[14rem_1fr_1fr_6rem] md:gap-10">
                <dt className="text-[15px] font-medium">
                  <span className="mr-2 font-mono text-[13px] text-faint">{rule.id}</span>
                  {rule.name}
                </dt>
                <dd className="text-[15px] leading-relaxed">
                  {rule.does} <span className="text-muted">Applies to {rule.applies}.</span>
                </dd>
                <dd className="text-[15px] leading-relaxed">
                  <Link href={rule.example.href} className="underline decoration-line-strong underline-offset-4 hover:decoration-ink">
                    {rule.example.text}
                  </Link>
                </dd>
                <dd className="text-[15px] tabular-nums text-muted md:text-right">
                  {TOTALS.byRule[rule.id].toLocaleString("en-US")} facts
                </dd>
              </div>
            ))}
          </dl>
        </section>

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
