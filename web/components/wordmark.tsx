import Link from "next/link";

/** Text wordmark with a small three-node graph glyph (drawn here, no image asset). */
export function Wordmark() {
  return (
    <Link href="/" aria-label="MedGraph home" className="flex items-center gap-2 font-semibold tracking-tight">
      <svg aria-hidden viewBox="0 0 20 20" className="h-5 w-5 text-accent-600 dark:text-accent-400">
        <path d="M5 14 L10 5 L15 14 Z" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
        <circle cx="10" cy="5" r="2.4" fill="currentColor" />
        <circle cx="5" cy="14" r="2.4" fill="currentColor" />
        <circle cx="15" cy="14" r="2.4" className="fill-background" stroke="currentColor" strokeWidth="1.5" />
      </svg>
      <span>
        Med<span className="text-accent-700 dark:text-accent-300">Graph</span>
      </span>
    </Link>
  );
}
