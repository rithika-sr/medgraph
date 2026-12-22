import Link from "next/link";
import type { ReactNode } from "react";

export type Crumb = { label: string; href?: string; mono?: boolean };

/** Breadcrumb trail; the last crumb is the current page. */
export function Breadcrumbs({ crumbs }: { crumbs: Crumb[] }) {
  return (
    <nav aria-label="Breadcrumb" className="text-sm text-neutral-500">
      <ol className="flex flex-wrap items-center gap-x-1.5">
        {crumbs.map((crumb, i) => (
          <li key={`${i}-${crumb.label}`} className="flex items-center gap-x-1.5">
            {i > 0 && <span aria-hidden className="text-neutral-300 dark:text-neutral-700">/</span>}
            {crumb.href ? (
              <Link href={crumb.href} className={`hover:text-neutral-800 hover:underline dark:hover:text-neutral-200 ${crumb.mono ? "font-mono" : ""}`}>
                {crumb.label}
              </Link>
            ) : (
              <span aria-current="page" className={`text-neutral-700 dark:text-neutral-300 ${crumb.mono ? "font-mono" : ""}`}>
                {crumb.label}
              </span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}

/** Standard page header: optional breadcrumbs and eyebrow, title, one-line explainer. */
export function PageHeader({
  crumbs,
  eyebrow,
  title,
  description,
}: {
  crumbs?: Crumb[];
  eyebrow?: string;
  title: ReactNode;
  description?: ReactNode;
}) {
  return (
    <header className="space-y-3">
      {crumbs && <Breadcrumbs crumbs={crumbs} />}
      <div className="space-y-1.5">
        {eyebrow && (
          <p className="text-xs font-medium uppercase tracking-[0.14em] text-accent-700 dark:text-accent-300">{eyebrow}</p>
        )}
        <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="max-w-3xl text-neutral-600 dark:text-neutral-400">{description}</p>}
      </div>
    </header>
  );
}

/** Section heading with a one-line explainer, used inside pages. */
export function SectionHeading({ id, title, description }: { id: string; title: string; description?: ReactNode }) {
  return (
    <div className="space-y-0.5">
      <h2 id={id} className="text-lg font-semibold tracking-tight">{title}</h2>
      {description && <p className="text-sm text-neutral-500">{description}</p>}
    </div>
  );
}
