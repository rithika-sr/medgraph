/** Key for the entity graph: solid edges are stated, dashed accent edges were inferred. */
export function GraphLegend() {
  return (
    <span className="flex items-center gap-4 text-muted">
      <span className="flex items-center gap-2">
        <svg aria-hidden width="22" height="2">
          <line x1="0" y1="1" x2="22" y2="1" stroke="var(--color-line-strong)" strokeWidth="2" />
        </svg>
        Stated
      </span>
      <span className="flex items-center gap-2">
        <svg aria-hidden width="22" height="2">
          <line x1="0" y1="1" x2="22" y2="1" stroke="var(--color-accent-500)" strokeWidth="2" strokeDasharray="4 3" />
        </svg>
        Inferred
      </span>
    </span>
  );
}
