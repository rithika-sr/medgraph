import Link from "next/link";
import type { ReactNode } from "react";

export type Crumb = { label: string; href?: string; mono?: boolean };

/** Breadcrumb trail; the last crumb is the current page. */
export function Breadcrumbs({ crumbs }: { crumbs: Crumb[] }) {
  return (
    <nav aria-label="Breadcrumb" className="text-[13px] text-muted">
      <ol className="flex flex-wrap items-center gap-x-2">
        {crumbs.map((crumb, i) => (
          <li key={`${i}-${crumb.label}`} className="flex items-center gap-x-2">
            {i > 0 && <span aria-hidden className="text-line-strong">/</span>}
            {crumb.href ? (
              <Link href={crumb.href} className={`transition-colors hover:text-ink ${crumb.mono ? "font-mono" : ""}`}>
                {crumb.label}
              </Link>
            ) : (
              <span aria-current="page" className={`text-ink ${crumb.mono ? "font-mono" : ""}`}>
                {crumb.label}
              </span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}

/** Page header: optional breadcrumbs, a large title, one short line. */
export function PageHeader({
  crumbs,
  eyebrow,
  title,
  description,
  aside,
}: {
  crumbs?: Crumb[];
  eyebrow?: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  aside?: ReactNode;
}) {
  return (
    <header className="space-y-6 pb-10 pt-14 sm:pt-20">
      {crumbs && <Breadcrumbs crumbs={crumbs} />}
      <div className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
        <div className="max-w-3xl space-y-4">
          {eyebrow && <p className="text-sm text-muted">{eyebrow}</p>}
          <h1 className="text-[2.5rem] font-semibold leading-[1.05] tracking-[-0.035em] sm:text-6xl">{title}</h1>
          {description && <p className="max-w-2xl text-lg leading-relaxed text-muted">{description}</p>}
        </div>
        {aside}
      </div>
    </header>
  );
}

/** Section heading with an optional short line, used inside pages. */
export function SectionHeading({
  id,
  title,
  description,
  aside,
}: {
  id: string;
  title: string;
  description?: ReactNode;
  aside?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 border-b border-line pb-4">
      <div className="space-y-1">
        <h2 id={id} className="scroll-mt-20 text-xl font-semibold tracking-[-0.02em]">{title}</h2>
        {description && <p className="text-sm text-muted">{description}</p>}
      </div>
      {aside}
    </div>
  );
}
