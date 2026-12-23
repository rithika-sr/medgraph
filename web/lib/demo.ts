/**
 * The landing page's worked example, derived at build time from the committed
 * snapshot (seed-42 synthetic data through the real API routes). Nothing here
 * is hand-written: the chain, the rule and the agent run are read from the
 * snapshot, and the build fails if the snapshot stops containing them.
 */

import type { AgentAnswer, EntityDetail, InferredFact, Reasoning, Triple } from "@/lib/api";
import { parseTerm } from "@/lib/rdf";
import agentExamples from "@/public/snapshot/agent-examples.json";
import part1 from "@/public/snapshot/entity/Part/PART-0001.json";
import part4 from "@/public/snapshot/entity/Part/PART-0004.json";
import part5 from "@/public/snapshot/entity/Part/PART-0005.json";
import manifest from "@/public/snapshot/manifest.json";
import part4Reasoning from "@/public/snapshot/reason/Part/PART-0004.json";

export type DemoRecord = { id: string; name: string; fields: [string, string][] };

export type Demo = {
  /** Subject, middle and end of the chain, in order. */
  records: [DemoRecord, DemoRecord, DemoRecord];
  stated: [Triple, Triple];
  inferred: InferredFact;
  /** How many facts the reasoner inferred for the first record, all rules. */
  inferredForSubject: number;
};

export type DemoAgentRun = {
  question: string;
  result: AgentAnswer;
  model: string;
  recordedOn: string;
};

const ENTITIES = new Map(
  [part1, part4, part5].map((d) => [(d as unknown as EntityDetail).entity.id, (d as unknown as EntityDetail).entity]),
);

function idOf(curie: string): string {
  const term = parseTerm(curie);
  if (term.kind !== "entity") throw new Error(`demo: expected an entity, got ${curie}`);
  return term.id;
}

function record(curie: string): DemoRecord {
  const id = idOf(curie);
  const e = ENTITIES.get(id);
  if (!e) throw new Error(`demo: ${id} is not in the snapshot imports`);
  return {
    id,
    name: String(e.name),
    fields: [
      ["criticality", String(e.criticality)],
      ["part of", String(e.part_of_system_id)],
    ],
  };
}

function buildDemo(): Demo {
  const reasoning = part4Reasoning as unknown as Reasoning;
  // The first transitive (R1) inference for PART-0004: a two-step dependency chain.
  const inferred = reasoning.inferred.find((f) => f.rule === "R1" && f.from.length === 2);
  if (!inferred) throw new Error("demo: the snapshot has no R1 chain for PART-0004");
  const [first, second] = inferred.from as [Triple, Triple];
  return {
    records: [record(first.s), record(first.o), record(second.o)],
    stated: [first, second],
    inferred,
    inferredForSubject: reasoning.inferred.length,
  };
}

export const DEMO = buildDemo();

/** The recorded agent run that asks about the same chain. */
export const DEMO_RUN: DemoAgentRun = (() => {
  const subject = DEMO.records[0].id;
  const run = agentExamples.runs.find((r) => r.question.includes(subject));
  if (!run) throw new Error(`demo: no recorded agent run mentions ${subject}`);
  return {
    question: run.question,
    result: run.result as unknown as AgentAnswer,
    model: agentExamples.model,
    recordedOn: agentExamples.recorded_on,
  };
})();

export const TOTALS = {
  entities: Object.values(manifest.entities).reduce((a, b) => a + b, 0),
  kinds: Object.keys(manifest.entities).length,
  asserted: manifest.graph.asserted,
  inferred: manifest.graph.inferred,
  byRule: manifest.graph.by_rule as Record<string, number>,
};
