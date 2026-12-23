import { Suspense } from "react";

import { Container } from "@/components/container";
import { ActiveNav, NavLinks } from "@/components/site-nav";
import { Wordmark } from "@/components/wordmark";

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-30 border-b border-line/70 bg-paper/80 backdrop-blur-xl backdrop-saturate-150">
      <Container className="flex h-14 items-center justify-between gap-3 sm:gap-6">
        <Wordmark />
        <Suspense fallback={<NavLinks current="" />}>
          <ActiveNav />
        </Suspense>
      </Container>
    </header>
  );
}
