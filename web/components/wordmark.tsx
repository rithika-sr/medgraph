import Link from "next/link";

/** The mark: two stated links (solid) and one derived link (dashed), drawn inline. */
export function Mark({ className = "h-5 w-5" }: { className?: string }) {
  return (
    <svg aria-hidden viewBox="0 0 24 24" className={className} fill="none">
      <path d="M6 17 L12 6 L18 17" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      <path d="M6.5 18.5 H17.5" stroke="var(--color-accent-500)" strokeWidth="1.6" strokeLinecap="round" strokeDasharray="2 2.4" />
      <circle cx="12" cy="6" r="2.6" fill="currentColor" />
      <circle cx="6" cy="17" r="2.6" fill="currentColor" />
      <circle cx="18" cy="17" r="2.6" fill="currentColor" />
    </svg>
  );
}

export function Wordmark() {
  return (
    <Link href="/" aria-label="MedGraph home" className="flex items-center gap-2 text-[15px] font-semibold tracking-[-0.01em]">
      <Mark />
      <span>MedGraph</span>
    </Link>
  );
}
