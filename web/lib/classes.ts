import type { ClassName } from "@/lib/api";

/** Short human descriptions of the 9 ontology classes (home page and browse headers). */
export const CLASS_INFO: Record<ClassName, { title: string; singular: string; blurb: string }> = {
  Department: { title: "Departments", singular: "Department", blurb: "Field-service departments that employ engineers" },
  HospitalSite: { title: "Hospital sites", singular: "Hospital site", blurb: "Sites where product systems are installed" },
  FieldServiceEngineer: { title: "Field service engineers", singular: "Field service engineer", blurb: "Engineers assigned to work orders" },
  ProductSystem: { title: "Product systems", singular: "Product system", blurb: "Installed medical-device systems" },
  Part: { title: "Parts", singular: "Part", blurb: "Components of systems, with part dependencies" },
  ServiceProcedure: { title: "Service procedures", singular: "Service procedure", blurb: "Documented maintenance procedures" },
  KnowledgeArticle: { title: "Knowledge articles", singular: "Knowledge article", blurb: "Articles documenting equipment" },
  Incident: { title: "Incidents", singular: "Incident", blurb: "Reported problems affecting equipment" },
  WorkOrder: { title: "Work orders", singular: "Work order", blurb: "Work addressing incidents" },
};
