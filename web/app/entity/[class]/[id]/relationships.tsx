import Link from "next/link";

import { Notice } from "@/components/status";
import type { Relationship } from "@/lib/api";

/** Directly related records, grouped by direction and relationship. */
export function Relationships({ relationships }: { relationships: Relationship[] }) {
  if (relationships.length === 0) {
    return <Notice title="No related records." />;
  }
  const groups = new Map<string, Relationship[]>();
  for (const rel of relationships) {
    const key = `${rel.direction} ${rel.predicate}`;
    groups.set(key, [...(groups.get(key) ?? []), rel]);
  }
  return (
    <dl data-testid="relationships" className="grid gap-x-10 gap-y-6 sm:grid-cols-2">
      {[...groups.entries()].map(([key, rels]) => {
        const { direction, predicate } = rels[0];
        return (
          <div key={key}>
            <dt className="flex items-baseline gap-2 font-mono text-xs text-muted">
              {direction === "incoming" && <span aria-label="incoming">←</span>}
              {predicate}
              {direction === "outgoing" && <span aria-label="outgoing">→</span>}
              <span className="font-sans text-faint">{rels.length}</span>
            </dt>
            <dd className="mt-2 flex flex-wrap gap-1.5">
              {rels.map((rel) => (
                <Link
                  key={`${rel.class}/${rel.id}`}
                  href={`/entity/${rel.class}/${rel.id}`}
                  title={rel.class}
                  className="rounded-full bg-mist px-2.5 py-1 font-mono text-[12.5px] transition-colors hover:bg-line"
                >
                  {rel.id}
                </Link>
              ))}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
