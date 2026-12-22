import Link from "next/link";

import { HealthIndicator } from "@/components/health-indicator";
import { SITE } from "@/lib/site";

export function SiteFooter() {
  return (
    <footer className="border-t border-neutral-200 dark:border-neutral-800">
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-3 px-6 py-5 text-xs text-neutral-500 sm:flex-row sm:items-center sm:justify-between">
        <p>
          Synthetic demo data. Built by {SITE.author}.
        </p>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <Link href="/about" className="hover:text-neutral-800 hover:underline dark:hover:text-neutral-200">
            How this works
          </Link>
          {SITE.repoUrl ? (
            <a href={SITE.repoUrl} className="hover:text-neutral-800 hover:underline dark:hover:text-neutral-200">
              Source &amp; README
            </a>
          ) : (
            <span data-testid="repo-placeholder" title="The public repository link will be added when it is published.">
              Source &amp; README: link coming soon
            </span>
          )}
          <HealthIndicator />
        </div>
      </div>
    </footer>
  );
}
