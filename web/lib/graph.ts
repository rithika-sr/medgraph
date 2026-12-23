import type { GraphNeighbor } from "@/components/entity-graph";
import type { InferredFact, Relationship } from "@/lib/api";
import { parseTerm } from "@/lib/rdf";

/**
 * Graph neighbours for one entity: every stated relationship, plus entities
 * that only an inferred fact links to it (for example a transitive dependency).
 * Inferred facts between already-linked entities (inverses) are not drawn twice.
 */
export function neighborsFrom(
  centerCurie: string,
  relationships: Relationship[],
  inferred: InferredFact[] = [],
  labels: ReadonlyMap<string, string> = new Map(),
): GraphNeighbor[] {
  const out: GraphNeighbor[] = [];
  const seen = new Set<string>();
  const linked = new Set<string>();
  for (const rel of relationships) {
    const key = `${rel.direction} ${rel.predicate} ${rel.class}/${rel.id}`;
    if (seen.has(key)) continue;
    seen.add(key);
    linked.add(`${rel.class}/${rel.id}`);
    out.push({ id: rel.id, class: rel.class, predicate: rel.predicate, direction: rel.direction, label: labels.get(rel.id) });
  }
  for (const fact of inferred) {
    const { s, p, o } = fact.triple;
    const outgoing = s === centerCurie;
    if (!outgoing && o !== centerCurie) continue;
    const other = parseTerm(outgoing ? o : s);
    if (other.kind !== "entity") continue;
    const ref = `${other.className}/${other.id}`;
    if (linked.has(ref)) continue;
    linked.add(ref);
    out.push({
      id: other.id,
      class: other.className,
      predicate: p,
      direction: outgoing ? "outgoing" : "incoming",
      inferred: true,
      label: labels.get(other.id),
    });
  }
  return out;
}

/** A label short enough for a graph node: "Low tidal volume alarm: Ventilator..." -> "Low tidal volume alarm". */
export function shortLabel(label: string): string {
  const cut = label.split(/: | \(/)[0];
  return cut.length > 30 ? `${cut.slice(0, 29).trimEnd()}\u2026` : cut;
}

/** id -> short label, from summary rows such as a search index or entity lists. */
export function labelMap(rows: { id: string; label: string }[]): Map<string, string> {
  return new Map(rows.filter((r) => r.label && r.label !== r.id).map((r) => [r.id, shortLabel(r.label)]));
}
