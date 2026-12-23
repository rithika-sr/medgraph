/** Product framing shared by the header, footer, landing and about pages. */
export const SITE = {
  name: "MedGraph",
  tagline: "Knowledge that shows its work.",
  description:
    "A knowledge graph for an invented medical-device field-service company. It links records, derives new facts with explicit rules, proves each one, and answers questions only from what it can show.",
  author: "Rithika Sankar Rajeswari",
  // Public repository; the footer and agent page link to it when set.
  repoUrl: "https://github.com/rithika-sr/medgraph" as string | null,
};

export const NAV = [
  { href: "/questions", label: "Questions" },
  { href: "/explore", label: "Explore" },
  { href: "/search", label: "Search" },
  { href: "/agent", label: "Ask" },
  { href: "/about", label: "How it works" },
] as const;

/** Which nav item a path belongs to. Record pages and type lists sit under Explore. */
export function navSection(pathname: string): string {
  if (pathname.startsWith("/questions")) return "/questions";
  if (pathname.startsWith("/agent")) return "/agent";
  if (pathname.startsWith("/about")) return "/about";
  if (pathname.startsWith("/search")) return "/search";
  if (/^\/(explore|entities|entity)(\/|$)/.test(pathname)) return "/explore";
  return "";
}
