import Link from "next/link";

import { PageHeader } from "@/components/page-header";
import { SearchForm } from "@/components/search-form";
import { CLASS_NAMES } from "@/lib/api";
import { CLASS_INFO } from "@/lib/classes";

export default function ExplorePage() {
  return (
    <main className="space-y-8">
      <PageHeader
        eyebrow="Explore"
        title="Explore the knowledge graph"
        description="Search by name or title, or browse an entity type. Every entity page shows its relationships and which facts were stated versus inferred, with proofs."
      />

      <SearchForm />

      <section>
        <h2 className="mb-3 text-sm font-medium uppercase tracking-wide text-neutral-500">Entity types</h2>
        <ul data-testid="class-list" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {CLASS_NAMES.map((name) => (
            <li key={name}>
              <Link
                href={`/entities/${name}`}
                className="block h-full rounded-lg border border-neutral-200 bg-white px-4 py-3 hover:border-accent-300 hover:shadow-sm dark:border-neutral-800 dark:bg-neutral-950 dark:hover:border-accent-800"
              >
                <span className="block font-medium">{CLASS_INFO[name].title}</span>
                <span className="block font-mono text-xs text-neutral-500">{name}</span>
                <span className="mt-1 block text-sm text-neutral-600 dark:text-neutral-400">{CLASS_INFO[name].blurb}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
