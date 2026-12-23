import Link from "next/link";

import { classForId } from "@/lib/ids";

/** Text with every entity ID in it turned into a link to that record's page. */
export function LinkedIds({ text }: { text: string }) {
  const parts = text.split(/\b([A-Z]+-\d+)\b/);
  return (
    <>
      {parts.map((part, i) => {
        const cls = i % 2 === 1 ? classForId(part) : null;
        return cls ? (
          <Link
            key={i}
            href={`/entity/${cls}/${part}`}
            className="whitespace-nowrap font-mono text-[0.9em] underline decoration-line-strong underline-offset-4 transition-colors hover:decoration-ink"
          >
            {part}
          </Link>
        ) : (
          <span key={i}>{part}</span>
        );
      })}
    </>
  );
}
