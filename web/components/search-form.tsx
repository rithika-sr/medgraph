import Form from "next/form";

/** Submits to /search?q=… with client-side navigation (built into Next, no extra lib). */
export function SearchForm({ defaultValue = "" }: { defaultValue?: string }) {
  return (
    <Form action="/search" className="flex w-full max-w-xl gap-2" role="search">
      <input
        name="q"
        type="search"
        required
        maxLength={100}
        defaultValue={defaultValue}
        placeholder="Search names and titles, e.g. pump"
        aria-label="Search entities"
        className="min-w-0 flex-1 rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm outline-none focus:border-neutral-500 dark:border-neutral-700 dark:bg-neutral-900"
      />
      <button
        type="submit"
        className="rounded-md bg-neutral-900 px-4 py-2 text-sm font-medium text-white hover:bg-neutral-700 dark:bg-neutral-100 dark:text-neutral-900 dark:hover:bg-neutral-300"
      >
        Search
      </button>
    </Form>
  );
}
