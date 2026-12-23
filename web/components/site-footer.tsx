import Link from "next/link";

import { Container } from "@/components/container";
import { HealthIndicator } from "@/components/health-indicator";
import { Mark } from "@/components/wordmark";
import { SITE } from "@/lib/site";

export function SiteFooter() {
  return (
    <footer className="mt-24 border-t border-line">
      <Container className="flex flex-col gap-6 py-10 text-[13px] text-muted sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <Mark className="h-4 w-4 text-ink" />
          <p>
            Synthetic data, invented for this demo. Built by {SITE.author}.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
          <Link href="/about" className="transition-colors hover:text-ink">
            How it works
          </Link>
          {SITE.repoUrl ? (
            <a href={SITE.repoUrl} className="transition-colors hover:text-ink">
              Source on GitHub
            </a>
          ) : (
            <span data-testid="repo-placeholder">Source: link coming soon</span>
          )}
          <HealthIndicator />
        </div>
      </Container>
    </footer>
  );
}
