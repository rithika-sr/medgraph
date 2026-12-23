import { TOTALS } from "@/lib/demo";

/** The system as four stages, each naming the component and the technology behind it. */

type Node = { name: string; tech: string; note: string };

const LANES: { title: string; nodes: Node[] }[] = [
  {
    title: "Generate",
    nodes: [
      { name: "Synthetic data", tech: "Python · seed 42", note: `${TOTALS.kinds} kinds of record, all invented` },
      { name: "Ontology", tech: "OWL · SHACL", note: "Classes, relationships, constraints" },
    ],
  },
  {
    title: "Store and reason",
    nodes: [
      { name: "Warehouse", tech: "Snowflake", note: "Read through a SELECT-only role" },
      { name: "Graph and reasoner", tech: "rdflib", note: "Three rules, a proof per fact" },
    ],
  },
  {
    title: "Serve",
    nodes: [
      { name: "API", tech: "FastAPI", note: "Read-only routes, no writes" },
      { name: "Retrieval", tech: "BM25 · graph signals", note: "Ranks article and procedure sections" },
    ],
  },
  {
    title: "Use",
    nodes: [
      { name: "Agent", tech: "Routes · local model", note: "Fixed routes first; every claim verified" },
      { name: "This site", tech: "Next.js", note: "Live API, or a static snapshot of it" },
    ],
  },
];

export function Architecture() {
  return (
    <ol data-testid="architecture" className="grid gap-4 lg:grid-cols-4 lg:gap-0">
      {LANES.map((lane, i) => (
        <li key={lane.title} className="relative lg:pr-10">
          <p className="mb-3 flex items-center gap-2 text-[13px] text-muted">
            <span className="font-mono text-faint">{i + 1}</span> {lane.title}
          </p>
          <div className="space-y-3">
            {lane.nodes.map((n) => (
              <ArchNode key={n.name} {...n} />
            ))}
          </div>
          {i < LANES.length - 1 && (
            <span aria-hidden className="absolute right-3 top-[3.6rem] hidden text-faint lg:block">
              →
            </span>
          )}
        </li>
      ))}
    </ol>
  );
}

function ArchNode({ name, tech, note }: Node) {
  return (
    <div className="rounded-panel border border-line bg-paper px-4 py-4">
      <p className="font-medium">{name}</p>
      <p className="font-mono text-[11.5px] text-faint">{tech}</p>
      <p className="mt-2 text-[13px] text-muted">{note}</p>
    </div>
  );
}

