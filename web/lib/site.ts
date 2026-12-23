/** Product framing shared by the header, footer, landing and about pages. */
export const SITE = {
  name: "MedGraph",
  tagline: "A knowledge-graph assistant for medical-device field service — grounded answers, with their proof.",
  author: "Rithika Sankar Rajeswari",
  // Public repository; the footer shows a placeholder when this is null.
  repoUrl: "https://github.com/rithika-sr/medgraph" as string | null,
};

export const NAV = [
  { href: "/", label: "Home" },
  { href: "/explore", label: "Explore" },
  { href: "/agent", label: "Agent" },
] as const;

/** Which nav item a path belongs to (entity, browse and search screens are part of Explore). */
export function navSection(pathname: string): string {
  if (pathname === "/") return "/";
  if (pathname.startsWith("/agent")) return "/agent";
  if (/^\/(explore|search|entities|entity)(\/|$)/.test(pathname)) return "/explore";
  return "";
}
