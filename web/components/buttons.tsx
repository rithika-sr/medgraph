import Link from "next/link";
import type { ReactNode } from "react";

const BASE =
  "inline-flex h-11 items-center rounded-control px-5 text-[15px] font-medium transition active:scale-[0.98]";

export function PrimaryLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} className={`${BASE} bg-ink text-paper hover:bg-ink/85`}>
      {children}
    </Link>
  );
}

export function SecondaryLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} className={`${BASE} text-ink ring-1 ring-line-strong hover:bg-mist`}>
      {children}
    </Link>
  );
}

/** A quiet text link with a sliding arrow. */
export function ArrowLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} className="group inline-flex items-center gap-1.5 text-[15px] font-medium">
      {children}
      <span aria-hidden className="transition-transform duration-300 group-hover:translate-x-1">
        →
      </span>
    </Link>
  );
}
