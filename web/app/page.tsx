import Link from "next/link";

import { SITE } from "@/lib/site";

const FEATURES = [
  {
    title: "Explore the knowledge graph",
    body: "Browse sites, product systems, parts, incidents, work orders and more, and follow every relationship between them.",
    href: "/explore",
    cta: "Open the explorer",
  },
  {
    title: "See the reasoning",
    body: "Stated facts and inferred facts side by side. Every inference opens to its proof: the rule, the source facts, the ontology axioms.",
    href: "/entity/ProductSystem/SYS-005",
    cta: "View an example: SYS-005",
  },
  {
    title: "Ask the grounded agent",
    body: "Plain-language questions answered only from read-only tools, with the full tool trace. Answers citing anything no tool returned are withheld.",
    href: "/agent",
    cta: "Ask a question",
  },
  {
    title: "Validated synthetic data",
    body: "A seeded, invented field-service world, checked against SHACL shapes and served from Snowflake through a SELECT-only role.",
    href: "/entities/Incident",
    cta: "Browse incidents",
  },
] as const;

const STEPS = [
  { title: "Synthetic data", body: "One seeded generator loads Snowflake and builds the graph from the same records." },
  { title: "Ontology & graph", body: "An OWL ontology with SHACL constraints types every entity and relationship." },
  { title: "Bounded reasoner", body: "Three rules — transitivity, inverses, subclasses — each inference with one proof." },
  { title: "Grounded agent", body: "A local LLM calls typed read-only tools; an ID check in code guards every answer." },
] as const;

export default function Home() {
  return (
    <main className="space-y-20">
      <section className="max-w-3xl space-y-6 pt-6">
        <p className="text-xs font-medium uppercase tracking-[0.18em] text-accent-700 dark:text-accent-300">
          Field-service knowledge assistant · demo
        </p>
        <h1 className="text-4xl font-semibold leading-tight tracking-tight sm:text-5xl">{SITE.tagline}</h1>
        <p className="max-w-2xl text-lg text-neutral-600 dark:text-neutral-400">
          {SITE.name} models an invented medical-device service world as a validated knowledge graph. Engineers can
          look things up, see why a fact holds, and ask questions — and every answer shows where it came from.
        </p>
        <div className="flex flex-wrap gap-3">
          <Link
            href="/agent"
            className="rounded-md bg-accent-700 px-5 py-2.5 text-sm font-medium text-white hover:bg-accent-800 dark:bg-accent-300 dark:text-accent-950 dark:hover:bg-accent-200"
          >
            Ask the agent
          </Link>
          <Link
            href="/explore"
            className="rounded-md border border-neutral-300 px-5 py-2.5 text-sm font-medium hover:border-neutral-500 hover:bg-neutral-100 dark:border-neutral-700 dark:hover:border-neutral-500 dark:hover:bg-neutral-900"
          >
            Explore the graph
          </Link>
        </div>
      </section>

      <section aria-labelledby="features-heading" className="space-y-6">
        <h2 id="features-heading" className="text-sm font-medium uppercase tracking-wide text-neutral-500">
          What it does
        </h2>
        <ul data-testid="feature-cards" className="grid gap-4 sm:grid-cols-2">
          {FEATURES.map((feature) => (
            <li key={feature.title}>
              <Link
                href={feature.href}
                data-testid="feature-card"
                className="group flex h-full flex-col rounded-lg border border-neutral-200 bg-white p-5 hover:border-accent-300 hover:shadow-sm dark:border-neutral-800 dark:bg-neutral-950 dark:hover:border-accent-800"
              >
                <span className="font-semibold">{feature.title}</span>
                <span className="mt-2 flex-1 text-sm leading-relaxed text-neutral-600 dark:text-neutral-400">
                  {feature.body}
                </span>
                <span className="mt-4 text-sm font-medium text-accent-700 group-hover:underline dark:text-accent-300">
                  {feature.cta} →
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="how-heading" className="space-y-6">
        <h2 id="how-heading" className="text-sm font-medium uppercase tracking-wide text-neutral-500">
          How it works
        </h2>
        <ol data-testid="how-it-works" className="grid gap-px overflow-hidden rounded-lg border border-neutral-200 bg-neutral-200 sm:grid-cols-4 dark:border-neutral-800 dark:bg-neutral-800">
          {STEPS.map((step, i) => (
            <li key={step.title} className="bg-background p-5">
              <span className="font-mono text-xs text-accent-700 dark:text-accent-300">{String(i + 1).padStart(2, "0")}</span>
              <p className="mt-1 font-medium">{step.title}</p>
              <p className="mt-1 text-sm text-neutral-600 dark:text-neutral-400">{step.body}</p>
            </li>
          ))}
        </ol>
        <p className="text-sm text-neutral-500">
          All data is synthetic: every site, engineer, system and record was generated for this demo.{" "}
          <Link href="/about" className="text-accent-700 underline-offset-2 hover:underline dark:text-accent-300">
            Read the design choices →
          </Link>
        </p>
      </section>
    </main>
  );
}
