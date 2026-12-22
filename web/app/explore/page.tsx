import Link from "next/link";

import { SearchForm } from "@/components/search-form";
import { CLASS_NAMES } from "@/lib/api";
import { CLASS_INFO } from "@/lib/classes";

export default function ExplorePage() {
  return (
    <main className="space-y-8">
      <section className="space-y-2">
        <h1 className="text-2xl font-semibold">Explore the knowledge graph</h1>
        <p className="text-neutral-600 dark:text-neutral-400">
          Browse a synthetic medical-device field-service knowledge graph and see which facts were
          stated and which the reasoner inferred, with proofs.
        </p>
      </section>

      <SearchForm />

      <section>
        <h2 className="mb-3 text-sm font-medium uppercase tracking-wide text-neutral-500">Entity types</h2>
        <ul data-testid="class-list" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {CLASS_NAMES.map((name) => (
            <li key={name}>
              <Link
                href={`/entities/${name}`}
                className="block h-full rounded-md border border-neutral-200 px-4 py-3 hover:border-neutral-400 hover:bg-neutral-50 dark:border-neutral-800 dark:hover:border-neutral-600 dark:hover:bg-neutral-900"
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
