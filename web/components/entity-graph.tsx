import Link from "next/link";
import type { CSSProperties } from "react";

import type { ClassName } from "@/lib/api";

/** One node around the centre: a stated relationship, or a fact only the reasoner derived. */
export type GraphNeighbor = {
  id: string;
  class: ClassName;
  predicate: string; // e.g. "med:partOf"
  direction: "outgoing" | "incoming";
  inferred?: boolean;
  label?: string; // short human name, shown under the ID when known
};

export type GraphCenter = { id: string; class: ClassName; label?: string };

type Layout = {
  w: number;
  h: number;
  rx: number;
  ry: number;
  center: { w: number; h: number };
  side: number; // |cos(angle)| above which a label sits beside its dot rather than above or below
  compact: boolean; // narrow screens: no edge labels, shorter tags
};

// Desktop is wide; phones get a squarer canvas so labels keep their room.
const LAYOUTS: Record<"wide" | "wideCompact" | "tall", Layout> = {
  wideCompact: { w: 1000, h: 620, rx: 300, ry: 220, center: { w: 230, h: 64 }, side: 0.2, compact: true },
  wide: { w: 1000, h: 560, rx: 335, ry: 200, center: { w: 230, h: 64 }, side: 0.35, compact: false },
  tall: { w: 600, h: 680, rx: 200, ry: 262, center: { w: 210, h: 60 }, side: 0.12, compact: true },
};

const MAX_NODES = 18;

type Placed = GraphNeighbor & { x: number; y: number; angle: number; first: boolean };

/** Place neighbours on an ellipse, grouped by relationship, with a gap between groups. */
function place(neighbors: GraphNeighbor[], layout: Layout): Placed[] {
  const groups = new Map<string, GraphNeighbor[]>();
  for (const n of neighbors) {
    const key = `${n.inferred ? "z" : "a"} ${n.direction} ${n.predicate}`;
    groups.set(key, [...(groups.get(key) ?? []), n]);
  }
  const ordered = [...groups.values()];
  const gap = ordered.length > 1 ? 0.9 : 0;
  const slots = neighbors.length + gap * ordered.length;
  const cx = layout.w / 2;
  const cy = layout.h / 2;
  const placed: Placed[] = [];
  let slot = gap / 2;
  for (const group of ordered) {
    group.forEach((n, i) => {
      // Start at the top and go clockwise.
      const angle = -Math.PI / 2 + ((slot + 0.5) / Math.max(slots, 1)) * Math.PI * 2;
      placed.push({ ...n, angle, x: cx + layout.rx * Math.cos(angle), y: cy + layout.ry * Math.sin(angle), first: i === 0 });
      slot += 1;
    });
    slot += gap;
  }
  return placed;
}

const short = (predicate: string) => predicate.replace(/^med:/, "");

function GraphCanvas({
  center,
  nodes,
  hiddenCount,
  layout,
  highlight,
  highlightPredicate,
  animate,
  className,
}: {
  center: GraphCenter;
  nodes: Placed[];
  hiddenCount: number;
  layout: Layout;
  highlight?: string;
  highlightPredicate?: string;
  animate: boolean;
  className: string;
}) {
  const cx = layout.w / 2;
  const cy = layout.h / 2;
  const pct = (x: number, total: number) => `${(x / total) * 100}%`;
  const hl = nodes.find((n) => n.id === highlight);

  return (
    <div className={`relative select-none ${className}`} style={{ aspectRatio: `${layout.w} / ${layout.h}` }}>
      <svg viewBox={`0 0 ${layout.w} ${layout.h}`} className="absolute inset-0 h-full w-full" aria-hidden>
        {nodes.map((n, i) => {
          const len = Math.hypot(n.x - cx, n.y - cy);
          return (
            <line
              key={`${n.predicate}-${n.id}`}
              x1={cx}
              y1={cy}
              x2={n.x}
              y2={n.y}
              stroke={n.inferred ? "var(--color-accent-500)" : "var(--color-line-strong)"}
              strokeWidth={n.inferred ? 1.4 : 1}
              strokeDasharray={n.inferred ? "4 5" : undefined}
              className={animate && !n.inferred ? "draw" : undefined}
              style={animate ? ({ "--len": len, "--delay": `${0.25 + i * 0.045}s` } as CSSProperties) : undefined}
            />
          );
        })}
        {hl && <HighlightArc x1={cx} y1={cy} x2={hl.x} y2={hl.y} animate={animate} />}
        {nodes.map((n, i) => (
          <g
            key={`dot-${n.predicate}-${n.id}`}
            className={animate ? "fade-in" : undefined}
            style={animate ? ({ "--delay": `${0.5 + i * 0.045}s` } as CSSProperties) : undefined}
          >
            <circle cx={n.x} cy={n.y} r={n.id === highlight ? 9 : 7} fill="var(--color-paper)" />
            <circle
              cx={n.x}
              cy={n.y}
              r={n.id === highlight ? 6 : 4.5}
              fill={n.inferred ? "var(--color-paper)" : "var(--color-ink)"}
              stroke={n.inferred ? "var(--color-accent-500)" : "none"}
              strokeWidth={1.6}
            />
          </g>
        ))}
      </svg>

      {/* Predicate labels, once per group, at the middle of its first edge. */}
      {nodes
        .filter((n) => n.first && !layout.compact)
        .map((n) => (
          <span
            key={`p-${n.direction}-${n.predicate}-${n.inferred}`}
            aria-hidden
            className={`pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 whitespace-nowrap rounded-full bg-paper px-1.5 font-mono text-[10px] sm:text-[11px] ${
              n.inferred ? "text-accent-600" : "text-faint"
            } ${animate ? "fade-in" : ""}`}
            style={{
              left: pct(cx + (n.x - cx) * 0.56, layout.w),
              top: pct(cy + (n.y - cy) * 0.56, layout.h),
              ["--delay" as string]: "1.1s",
            }}
          >
            {n.direction === "incoming" ? "\u2190 " : ""}
            {short(n.predicate)}
            {n.direction === "outgoing" ? " \u2192" : ""}
          </span>
        ))}

      {/* Node labels: real links, placed outside each dot. */}
      {nodes.map((n, i) => {
        const cos = Math.cos(n.angle);
        const sin = Math.sin(n.angle);
        const horizontal = Math.abs(cos) > layout.side;
        const tx = horizontal ? (cos > 0 ? "0%" : "-100%") : "-50%";
        const ty = horizontal ? "-50%" : sin > 0 ? "0%" : "-100%";
        const dx = horizontal ? (cos > 0 ? 14 : -14) : 0;
        const dy = horizontal ? 0 : sin > 0 ? 12 : -12;
        return (
          <Link
            key={`l-${n.predicate}-${n.id}`}
            href={`/entity/${n.class}/${n.id}`}
            title={`${n.class} ${n.id}`}
            className={`absolute whitespace-nowrap rounded-md px-1.5 py-0.5 font-mono text-[10.5px] leading-5 transition-colors hover:bg-mist sm:text-[12.5px] ${
              n.inferred ? "text-accent-700" : "text-ink"
            } ${animate ? "fade-in" : ""}`}
            style={{
              left: `calc(${pct(n.x, layout.w)} + ${dx}px)`,
              top: `calc(${pct(n.y, layout.h)} + ${dy}px)`,
              transform: `translate(${tx}, ${ty})`,
              ["--delay" as string]: `${0.55 + i * 0.045}s`,
            }}
          >
            <span className="block">{n.id}</span>
            {n.label && (
              <span className="hidden max-w-[11rem] truncate font-sans text-[11.5px] leading-4 text-muted sm:block">{n.label}</span>
            )}
            {n.id === highlight && (
              <span className="mt-1 inline-block rounded-full bg-accent-50 px-2 py-0.5 text-[10px] text-accent-700 ring-1 ring-accent-200 sm:text-[11px]">
                inferred{highlightPredicate && !layout.compact ? ` · ${short(highlightPredicate)} \u2192 ${center.id}` : ""}
              </span>
            )}
          </Link>
        );
      })}


      {/* Centre node. */}
      <div
        className={`absolute flex -translate-x-1/2 -translate-y-1/2 flex-col items-center justify-center rounded-2xl bg-ink px-5 text-paper shadow-[0_12px_40px_-12px_rgba(11,12,12,0.45)] ${
          animate ? "rise" : ""
        }`}
        style={{ left: "50%", top: "50%", minWidth: `${(layout.center.w / layout.w) * 100}%`, minHeight: `${(layout.center.h / layout.h) * 100}%` }}
      >
        <span className="font-mono text-[12px] font-medium tracking-tight sm:text-[15px]">{center.id}</span>
        {center.label && <span className="mt-0.5 whitespace-nowrap text-[10px] text-paper/60 sm:text-xs">{center.label}</span>}
      </div>

      {hiddenCount > 0 && (
        <span className="absolute bottom-0 left-1/2 -translate-x-1/2 text-xs text-muted">and {hiddenCount} more</span>
      )}
    </div>
  );
}

function arcControl(x1: number, y1: number, x2: number, y2: number, bend = 34) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const len = Math.hypot(dx, dy) || 1;
  return { qx: (x1 + x2) / 2 - (dy / len) * bend, qy: (y1 + y2) / 2 + (dx / len) * bend };
}

/** A dashed accent arc beside a stated edge: the fact the reasoner added. */
function HighlightArc({ x1, y1, x2, y2, animate }: { x1: number; y1: number; x2: number; y2: number; animate: boolean }) {
  const { qx, qy } = arcControl(x1, y1, x2, y2);
  return (
    <path
      d={`M ${x1} ${y1} Q ${qx} ${qy} ${x2} ${y2}`}
      fill="none"
      stroke="var(--color-accent-500)"
      strokeWidth={1.8}
      strokeDasharray="5 5"
      strokeLinecap="round"
      className={animate ? "flow" : undefined}
    />
  );
}

/**
 * An entity and everything directly linked to it, as a small graph.
 * Solid edges are stated in the data; dashed accent edges were inferred.
 */
export function EntityGraph({
  center,
  neighbors,
  highlight,
  highlightPredicate,
  animate = false,
}: {
  center: GraphCenter;
  neighbors: GraphNeighbor[];
  /** ID of a neighbour to mark with a derived-fact arc (the landing page uses this). */
  highlight?: string;
  highlightPredicate?: string;
  animate?: boolean;
}) {
  const shown = neighbors.slice(0, MAX_NODES);
  const hidden = neighbors.length - shown.length;
  // Small graphs read better wide even on phones; larger ones need the taller canvas.
  const phone = shown.length <= 6 ? LAYOUTS.wideCompact : LAYOUTS.tall;
  return (
    <figure aria-label={`${center.id} and ${neighbors.length} linked entities`} className="w-full">
      <GraphCanvas
        center={center}
        nodes={place(shown, LAYOUTS.wide)}
        hiddenCount={hidden}
        layout={LAYOUTS.wide}
        highlight={highlight}
        highlightPredicate={highlightPredicate}
        animate={animate}
        className="hidden sm:block"
      />
      <GraphCanvas
        center={center}
        nodes={place(shown, phone)}
        hiddenCount={hidden}
        layout={phone}
        highlight={highlight}
        highlightPredicate={highlightPredicate}
        animate={animate}
        className="sm:hidden"
      />
    </figure>
  );
}
