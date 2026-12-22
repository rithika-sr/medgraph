"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { NAV, navSection } from "@/lib/site";

/** Nav links; `current` marks the active section ("" while the path is unknown). */
export function NavLinks({ current }: { current: string }) {
  return (
    <nav aria-label="Main" className="flex items-center gap-1 text-sm">
      {NAV.map(({ href, label }) => {
        const active = current === href;
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={`rounded-md px-3 py-1.5 ${
              active
                ? "bg-accent-50 font-medium text-accent-800 dark:bg-accent-950 dark:text-accent-200"
                : "text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900 dark:text-neutral-400 dark:hover:bg-neutral-900 dark:hover:text-neutral-100"
            }`}
          >
            {label}
          </Link>
        );
      })}
    </nav>
  );
}

/** Reads the path (request-time data), so it renders under Suspense. */
export function ActiveNav() {
  return <NavLinks current={navSection(usePathname())} />;
}
