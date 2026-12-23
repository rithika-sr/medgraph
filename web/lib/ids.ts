import type { ClassName } from "@/lib/api";

/** Entity ID prefixes, as the synthetic data generator assigns them. */
const PREFIX_CLASS: Record<string, ClassName> = {
  DEPT: "Department",
  FSE: "FieldServiceEngineer",
  INC: "Incident",
  KA: "KnowledgeArticle",
  PART: "Part",
  PROC: "ServiceProcedure",
  SITE: "HospitalSite",
  SYS: "ProductSystem",
  WO: "WorkOrder",
};

/** "PART-0004" -> "Part"; null for anything that is not a known ID shape. */
export function classForId(id: string): ClassName | null {
  const match = /^([A-Z]+)-\d+$/.exec(id);
  return match ? (PREFIX_CLASS[match[1]] ?? null) : null;
}
