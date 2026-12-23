import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { Architecture } from "@/components/architecture";
import { Container } from "@/components/container";
import { PageHeader } from "@/components/page-header";
import { TOTALS } from "@/lib/demo";
import evaluation from "@/public/snapshot/evaluation.json";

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
        answers clear questions with fixed graph queries, and asks a local model only when no route reads the
        question. Either way, each claim is checked against the evidence retrieved for it and against the dataset;
        a claim that fails is withheld.
      </>
    ),
    tradeoff: "Claims are checked by type, such as a relationship, count or quotation. Paraphrase and advice are not checked, so they are not shown.",
  },
  {
    title: "Read-only by construction",
    choice: "The API reads Snowflake through a SELECT-only role with secondary roles switched off, so the database itself refuses writes.",
    tradeoff: "At startup the API checks the rows against a committed manifest of dataset v1 and builds the graph from those same rows. If they do not match, the knowledge routes refuse to serve rather than mix versions.",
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

        <Measured />

        <section aria-labelledby="limits-heading" className="mt-28 grid gap-6 md:grid-cols-[14rem_1fr] md:gap-10">
          <h2 id="limits-heading" className="text-[15px] font-medium">
            What it does not do
          </h2>
          <ul className="space-y-2 text-[15px] leading-relaxed text-muted">
            <li>No sign-in. It is built to run on one machine.</li>
            <li>No writes. Nothing in the interface or the agent can change the data.</li>
            <li>No memory. Each question to the agent stands alone.</li>
            <li>No held-out results yet. The numbers above are on development questions, and the labels are assigned by rule, not reviewed by a person.</li>
          </ul>
        </section>
      </Container>
    </main>
  );
}

const pct = (x: number) => x.toFixed(3).replace(/^0/, "");

/** Measured results from the recorded Mission 05 runs (public/snapshot/evaluation.json). */
function Measured() {
  const r = evaluation.retrieval;
  const e = evaluation.end_to_end;
  const best = Math.max(...r.methods.map((m) => m.mrr));
  const [lo, hi] = r.final_dense_vs_served.ci95;
  return (
    <section aria-labelledby="measured-heading" className="mt-28">
      <h2 id="measured-heading" className="text-3xl font-semibold tracking-[-0.03em] sm:text-4xl">
        Measured, including where it lost.
      </h2>
      <p className="mt-4 max-w-2xl text-[15px] leading-relaxed text-muted">
        Six ways to find the right article or procedure for {r.questions} development questions. Graph signals (drop
        superseded revisions, follow a named article to its current revision, prefer the kind of document asked for)
        help every method. After them, embeddings add {pct(r.final_dense_vs_served.mrr_delta)} MRR over plain word
        matching, within the noise ({lo} to {hi}), so the site serves word matching plus the graph and needs no model
        to search.
      </p>
      <div className="mt-10 overflow-x-auto">
        <table data-testid="retrieval-table" className="w-full min-w-[36rem] border-t border-line text-[15px]">
          <thead>
            <tr className="text-left text-[13px] text-muted">
              <th className="py-3 pr-4 font-normal">Method</th>
              <th className="py-3 pr-4 text-right font-normal">Right document first</th>
              <th className="py-3 pr-4 text-right font-normal">In the top 5</th>
              <th className="py-3 pr-4 text-right font-normal">MRR</th>
              <th className="py-3 text-right font-normal">Older revision ranked above</th>
            </tr>
          </thead>
          <tbody>
            {r.methods.map((m) => (
              <tr key={m.method} className="border-t border-line">
                <td className="py-3.5 pr-4">
                  {m.name}
                  {m.served && <span className="ml-2 text-[13px] text-accent-700">served</span>}
                </td>
                <td className="py-3.5 pr-4 text-right tabular-nums">{Math.round(m.hit_at_1 * 100)}%</td>
                <td className="py-3.5 pr-4 text-right tabular-nums">{Math.round(m.hit_at_5 * 100)}%</td>
                <td className={`py-3.5 pr-4 text-right tabular-nums ${m.mrr === best ? "font-medium" : ""}`}>{pct(m.mrr)}</td>
                <td className="py-3.5 text-right tabular-nums text-muted">{m.older_revision_above}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-4 text-[13px] leading-relaxed text-faint">
        Development split only, scored against rule-derived labels. Two of the graph signals were designed after looking
        at failures on these same questions, so the gain on new questions is not established. MRR is the average of
        1 / rank of the first right document (1.0 means always first). Run {r.run}.
      </p>
      <dl className="mt-12 grid gap-8 border-t border-line pt-8 sm:grid-cols-3">
        <Result
          value={`${e.live_dev_run_offline_run1.expected_behaviour} of ${e.live_dev_run_offline_run1.questions}`}
          label="development questions answered as expected"
          note={`all by fixed graph routes, ${e.live_dev_run_offline_run1.model_calls} model calls`}
        />
        <Result
          value={`${e.live_regression_run_offline_run1.expected_behaviour} of ${e.live_regression_run_offline_run1.questions}`}
          label="regression questions, including two-hop and comparison"
          note="typed graph queries, no model"
        />
        <Result
          value={`${e.live_dev_run_offline_model_only_run1.expected_behaviour} of ${e.live_dev_run_offline_model_only_run1.questions}`}
          label="with routing off, the local model alone"
          note={`${e.live_dev_run_offline_model_only_run1.model_calls} model calls; the weakest path`}
        />
      </dl>
    </section>
  );
}

function Result({ value, label, note }: { value: string; label: string; note: string }) {
  return (
    <div>
      <dt className="sr-only">{label}</dt>
      <dd className="text-3xl font-semibold tracking-[-0.03em] tabular-nums">{value}</dd>
      <dd className="mt-1 text-[15px]">{label}</dd>
      <dd className="mt-0.5 text-[13px] text-faint">{note}</dd>
    </div>
  );
}
