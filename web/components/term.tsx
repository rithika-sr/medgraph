import Link from "next/link";

import { parseTerm } from "@/lib/rdf";

/** One triple position: entity IDs link to their detail page; everything is monospace. */
export function TermView({ text }: { text: string }) {
  const term = parseTerm(text);
  if (term.kind === "entity") {
    return (
      <Link
        href={`/entity/${term.className}/${term.id}`}
        title={term.text}
        className="font-mono text-accent-700 underline-offset-2 hover:underline dark:text-accent-300"
      >
        {term.className}/{term.id}
      </Link>
    );
  }
  if (term.kind === "literal") {
    return <span className="font-mono text-amber-800 dark:text-amber-400">&quot;{term.value}&quot;</span>;
  }
  return <span className="font-mono text-neutral-700 dark:text-neutral-300">{term.text}</span>;
}

/** A triple as "subject predicate object" on one line (wraps on narrow screens). */
export function TripleView({ s, p, o }: { s: string; p: string; o: string }) {
  return (
    <span className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 text-sm break-all">
      <TermView text={s} />
      <span className="font-mono text-neutral-500">{p}</span>
      <TermView text={o} />
    </span>
  );
}
