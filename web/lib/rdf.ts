// Helpers for showing the backend's compact CURIE triples to people.

import { isClassName, type ClassName } from "@/lib/api";

export type Term =
  | { kind: "entity"; className: ClassName; id: string; text: string }
  | { kind: "literal"; value: string; text: string }
  | { kind: "term"; text: string };

/** "id:Part/PART-0004" -> entity, "\"SN-207175\"" -> literal, "med:Person" -> term. */
export function parseTerm(text: string): Term {
  const entity = /^id:([A-Za-z]+)\/(.+)$/.exec(text);
  if (entity && isClassName(entity[1])) {
    return { kind: "entity", className: entity[1], id: entity[2], text };
  }
  const literal = /^"([\s\S]*)"(?:\^\^.+|@.+)?$/.exec(text);
  if (literal) return { kind: "literal", value: literal[1], text };
  return { kind: "term", text };
}

/** The reasoner's three rules, with the short names shown on every inferred fact. */
export const RULES: Record<string, { name: string; explains: string }> = {
  R1: { name: "transitive", explains: "A transitive relationship chains: if A relates to B and B to C, then A relates to C." },
  R2: { name: "inverse", explains: "Inverse relationships: a fact in one direction implies the fact in the other." },
  R3: { name: "subclass", explains: "Class hierarchy: a member of a class is also a member of every class above it." },
};

export function ruleLabel(rule: string): string {
  return RULES[rule] ? `${rule} · ${RULES[rule].name}` : rule;
}

/** "med:dependsOn" -> "depends on". */
export function predicateText(curie: string): string {
  const local = curie.includes(":") ? curie.slice(curie.indexOf(":") + 1) : curie;
  return local.replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase();
}

/**
 * A triple as a plain sentence, using record names where known:
 * "id:Part/PART-0004 rdf:type med:Equipment" -> "Collimator assembly is a kind of equipment".
 */
export function factSentence(t: { s: string; p: string; o: string }, labels?: ReadonlyMap<string, string>): string {
  const name = (text: string) => {
    const term = parseTerm(text);
    if (term.kind === "entity") return labels?.get(term.id) ?? term.id;
    if (term.kind === "literal") return term.value;
    return predicateText(term.text);
  };
  if (t.p === "rdf:type") return `${name(t.s)} is a kind of ${name(t.o)}`;
  return `${name(t.s)} ${predicateText(t.p)} ${name(t.o)}`;
}

/** Turn "installed_at_site_id" into "Installed at site id". */
export function humanize(key: string): string {
  const words = key.replace(/_/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}
