"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { NAV, navSection } from "@/lib/site";

/** Nav links; `current` marks the active section ("" while the path is unknown). */
export function NavLinks({ current }: { current: string }) {
  return (
    <nav aria-label="Main" className="-mr-2 flex items-center overflow-x-auto text-[13px] sm:text-sm">
      {NAV.map(({ href, label }) => {
        const active = current === href;
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={`whitespace-nowrap rounded-md px-1.5 py-1.5 transition-colors min-[400px]:px-2.5 sm:px-3 ${
              active ? "text-ink" : "text-muted hover:text-ink"
            } ${href === "/about" ? "hidden sm:inline" : ""}`}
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
