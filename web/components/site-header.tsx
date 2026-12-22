import { Suspense } from "react";

import { ActiveNav, NavLinks } from "@/components/site-nav";
import { Wordmark } from "@/components/wordmark";

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-10 border-b border-neutral-200 bg-background/90 backdrop-blur dark:border-neutral-800">
      <div className="mx-auto flex w-full max-w-5xl items-center justify-between gap-4 px-6 py-3">
        <Wordmark />
        <Suspense fallback={<NavLinks current="" />}>
          <ActiveNav />
        </Suspense>
      </div>
    </header>
  );
}
