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
  R1: { name: "transitive", explains: "a transitive property chains: a → b and b → c give a → c" },
  R2: { name: "inverse", explains: "owl:inverseOf: a fact implies its inverse fact" },
  R3: { name: "subclass", explains: "rdfs:subClassOf: an instance of a class is an instance of its superclasses" },
};

export function ruleLabel(rule: string): string {
  return RULES[rule] ? `${rule} · ${RULES[rule].name}` : rule;
}

/** Turn "installed_at_site_id" into "Installed at site id". */
export function humanize(key: string): string {
  const words = key.replace(/_/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}
