import type { Metadata } from "next";

import { Container } from "@/components/container";
import { PageHeader } from "@/components/page-header";
import data from "@/public/snapshot/insights.json";

import { Workspace, type Insights } from "./workspace";

export const metadata: Metadata = { title: "Questions" };

const fmt = (n: number) => n.toLocaleString("en-US");
const month = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-US", { month: "short", year: "numeric", timeZone: "UTC" });

export default function QuestionsPage() {
  const d = data as unknown as Insights;
  const gaps = d.coverage.find((c) => c.key === "gap");
  return (
    <main>
      <Container>
        <PageHeader
          title="What people ask."
          description="A simulated log of field-service questions, grouped into information needs and checked against what the knowledge base documents."
        />
        <dl data-testid="question-facts" className="grid grid-cols-2 gap-x-8 gap-y-6 border-y border-line py-7 sm:grid-cols-5">
          <Fact label="Questions in the corpus" value={fmt(d.corpus.questions)} />
          <Fact label="Demand records" value={fmt(d.demand.records)} note={`${fmt(d.demand.sessions)} sessions`} />
          <Fact label="Information needs" value={fmt(d.demand.needs)} note={`${fmt(d.demand.distinct_texts)} distinct wordings`} />
          <Fact label="Asked about a gap" value={fmt(gaps?.records ?? 0)} note={`${fmt(gaps?.needs ?? 0)} needs`} />
          <Fact label="Period" value={`${month(d.demand.from)} to ${month(d.demand.to)}`} small />
        </dl>
        <Workspace data={d} />
      </Container>
    </main>
  );
}

function Fact({ label, value, note, small }: { label: string; value: string; note?: string; small?: boolean }) {
  return (
    <div className="space-y-1">
      <dt className="text-[13px] text-muted">{label}</dt>
      <dd className={`font-semibold tracking-[-0.03em] tabular-nums ${small ? "pt-1.5 text-lg" : "text-3xl"}`}>{value}</dd>
      {note && <dd className="text-[13px] text-faint">{note}</dd>}
    </div>
  );
}
