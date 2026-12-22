import Link from "next/link";

import type { Relationship } from "@/lib/api";

/** Directly related entities, grouped by direction and predicate. */
export function Relationships({ relationships }: { relationships: Relationship[] }) {
  if (relationships.length === 0) {
    return <p className="text-sm text-neutral-500">No related entities.</p>;
  }
  const groups = new Map<string, Relationship[]>();
  for (const rel of relationships) {
    const key = `${rel.direction} ${rel.predicate}`;
    groups.set(key, [...(groups.get(key) ?? []), rel]);
  }
  return (
    <div data-testid="relationships" className="grid gap-3 sm:grid-cols-2">
      {[...groups.entries()].map(([key, rels]) => {
        const { direction, predicate } = rels[0];
        return (
          <div key={key} className="rounded-md border border-neutral-200 px-4 py-3 dark:border-neutral-800">
            <p className="text-sm">
              {direction === "outgoing" ? (
                <>this <span className="font-mono text-neutral-600 dark:text-neutral-400">{predicate}</span> →</>
              ) : (
                <>← <span className="font-mono text-neutral-600 dark:text-neutral-400">{predicate}</span> this</>
              )}
              <span className="ml-2 text-xs text-neutral-500">({rels.length})</span>
            </p>
            <ul className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
              {rels.map((rel) => (
                <li key={`${rel.class}/${rel.id}`}>
                  <Link
                    href={`/entity/${rel.class}/${rel.id}`}
                    title={rel.class}
                    className="font-mono text-sm text-blue-700 hover:underline dark:text-blue-400"
                  >
                    {rel.id}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </div>
  );
}
