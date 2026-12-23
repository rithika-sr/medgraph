import Link from "next/link";

import { parseTerm } from "@/lib/rdf";

/** One triple position: entity IDs link to their page; terms and literals are plain monospace. */
export function TermView({ text }: { text: string }) {
  const term = parseTerm(text);
  if (term.kind === "entity") {
    return (
      <Link
        href={`/entity/${term.className}/${term.id}`}
        title={`${term.className} ${term.id}`}
        className="font-mono text-ink underline decoration-line-strong underline-offset-[3px] transition hover:decoration-ink"
      >
        {term.id}
      </Link>
    );
  }
  if (term.kind === "literal") {
    return <span className="font-mono text-ink">&quot;{term.value}&quot;</span>;
  }
  return <span className="font-mono text-muted">{term.text}</span>;
}

/** A triple as "subject predicate object" on one line (wraps on narrow screens). */
export function TripleView({ s, p, o, size = "sm" }: { s: string; p: string; o: string; size?: "sm" | "lg" }) {
  return (
    <span
      className={`flex flex-wrap items-baseline gap-x-2 gap-y-0.5 break-all ${
        size === "lg" ? "text-lg leading-8 tracking-[-0.01em]" : "text-[13px] leading-6"
      }`}
    >
      <TermView text={s} />
      <span className="font-mono text-faint">{p}</span>
      <TermView text={o} />
    </span>
  );
}
