/** Product framing shared by the header, footer, landing and about pages. */
export const SITE = {
  name: "MedGraph",
  tagline: "Field-service knowledge, with the proof attached.",
  description:
    "A knowledge graph for medical-device field service. It links sites, systems, parts and incidents, infers what follows, and answers questions only from what it can show.",
  author: "Rithika Sankar Rajeswari",
  // Public repository; the footer and agent page link to it when set.
  repoUrl: "https://github.com/rithika-sr/medgraph" as string | null,
};

export const NAV = [
  { href: "/explore", label: "Explore" },
  { href: "/entity/ProductSystem/SYS-005", label: "Reasoning" },
  { href: "/agent", label: "Agent" },
  { href: "/about", label: "How it works" },
] as const;

/** Which nav item a path belongs to. The Reasoning item stands for entity pages. */
export function navSection(pathname: string): string {
  if (pathname.startsWith("/agent")) return "/agent";
  if (pathname.startsWith("/about")) return "/about";
  if (pathname.startsWith("/entity/")) return "/entity/ProductSystem/SYS-005";
  if (/^\/(explore|search|entities)(\/|$)/.test(pathname)) return "/explore";
  return "";
}
