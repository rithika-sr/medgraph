import type { ClassName } from "@/lib/api";

/** Short human descriptions of the 9 ontology classes (home page and browse headers). */
export const CLASS_INFO: Record<ClassName, { title: string; blurb: string }> = {
  Department: { title: "Departments", blurb: "Field-service departments that employ engineers" },
  HospitalSite: { title: "Hospital sites", blurb: "Sites where product systems are installed" },
  FieldServiceEngineer: { title: "Field service engineers", blurb: "Engineers assigned to work orders" },
  ProductSystem: { title: "Product systems", blurb: "Installed medical-device systems" },
  Part: { title: "Parts", blurb: "Components of systems, with part dependencies" },
  ServiceProcedure: { title: "Service procedures", blurb: "Documented maintenance procedures" },
  KnowledgeArticle: { title: "Knowledge articles", blurb: "Articles documenting equipment" },
  Incident: { title: "Incidents", blurb: "Reported problems affecting equipment" },
  WorkOrder: { title: "Work orders", blurb: "Work addressing incidents" },
};
