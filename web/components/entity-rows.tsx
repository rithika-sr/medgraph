import Link from "next/link";

import type { EntitySummary } from "@/lib/api";
import { CLASS_INFO } from "@/lib/classes";

/** A quiet list of entities: ID, name, and optionally the kind of record. */
export function EntityRows({ rows, showClass = false, testId }: { rows: EntitySummary[]; showClass?: boolean; testId?: string }) {
  return (
    <ul data-testid={testId} className="border-t border-line">
      {rows.map((row) => (
        <li key={`${row.class}/${row.id}`} className="border-b border-line">
          <Link
            href={`/entity/${row.class}/${row.id}`}
            className="group -mx-3 flex items-baseline gap-4 rounded-xl px-3 py-4 transition-colors hover:bg-mist sm:gap-8"
          >
            <span className="w-24 shrink-0 font-mono text-[13px] text-muted sm:w-28">{row.id}</span>
            <span className="min-w-0 flex-1 truncate text-[15px]">{row.label}</span>
            {showClass && <span className="hidden shrink-0 text-[13px] text-muted sm:inline">{CLASS_INFO[row.class].singular}</span>}
            <span aria-hidden className="shrink-0 text-faint transition-transform duration-300 group-hover:translate-x-0.5 group-hover:text-ink">
              →
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
