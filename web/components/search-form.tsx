import Form from "next/form";

/** Submits to /search?q=... with client-side navigation (built into Next, no extra lib). */
export function SearchForm({ defaultValue = "", autoFocus = false }: { defaultValue?: string; autoFocus?: boolean }) {
  return (
    <Form action="/search" role="search" className="group relative w-full max-w-2xl">
      <svg
        aria-hidden
        viewBox="0 0 20 20"
        className="pointer-events-none absolute left-5 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-faint"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
      >
        <circle cx="8.5" cy="8.5" r="5.5" />
        <path d="M13 13l4 4" strokeLinecap="round" />
      </svg>
      <input
        name="q"
        type="search"
        required
        maxLength={100}
        defaultValue={defaultValue}
        autoFocus={autoFocus}
        placeholder="Search sites, systems, parts, incidents"
        aria-label="Search entities"
        className="h-14 w-full rounded-control border border-line bg-paper pl-12 pr-28 text-base shadow-[0_1px_2px_rgba(0,0,0,0.04)] outline-none transition placeholder:text-faint focus:border-line-strong focus:shadow-[0_0_0_4px_rgba(11,12,12,0.05)]"
      />
      <button
        type="submit"
        className="absolute right-2 top-1/2 h-10 -translate-y-1/2 rounded-control bg-ink px-5 text-sm font-medium text-paper transition hover:bg-ink/85"
      >
        Search
      </button>
    </Form>
  );
}
