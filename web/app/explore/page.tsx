import type { Metadata } from "next";
import Link from "next/link";

import { Container } from "@/components/container";
import { PageHeader } from "@/components/page-header";
import { SearchForm } from "@/components/search-form";
import { CLASS_NAMES } from "@/lib/api";
import { CLASS_INFO } from "@/lib/classes";
import manifest from "@/public/snapshot/manifest.json";

export const metadata: Metadata = { title: "Explore" };

export default function ExplorePage() {
  return (
    <main>
      <Container>
        <PageHeader title="Explore the graph." description="Search by name, or open a kind of record." />
        <SearchForm />

        <section aria-labelledby="types-heading" className="mt-20">
          <h2 id="types-heading" className="mb-6 text-sm text-muted">
            Nine kinds of record
          </h2>
          <ul data-testid="class-list" className="grid gap-px overflow-hidden rounded-[24px] bg-line ring-1 ring-line sm:grid-cols-2 lg:grid-cols-3">
            {CLASS_NAMES.map((name) => (
              <li key={name} className="bg-paper">
                <Link href={`/entities/${name}`} className="group flex h-full flex-col justify-between gap-10 p-7 transition-colors hover:bg-mist/70">
                  <span className="flex items-start justify-between gap-4">
                    <span className="text-lg font-medium tracking-[-0.01em]">{CLASS_INFO[name].title}</span>
                    <span aria-hidden className="text-faint transition-transform duration-300 group-hover:translate-x-0.5 group-hover:text-ink">
                      →
                    </span>
                  </span>
                  <span className="flex items-end justify-between gap-4">
                    <span className="max-w-[16rem] text-sm leading-relaxed text-muted">{CLASS_INFO[name].blurb}</span>
                    <span className="text-3xl font-semibold tracking-[-0.03em] tabular-nums">{manifest.entities[name]}</span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      </Container>
    </main>
  );
}
