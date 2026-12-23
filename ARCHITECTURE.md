# MedGraph Architecture

> **Original design note, kept for history.** The system is now built; see
> [docs/architecture/SYSTEM_DESIGN.md](docs/architecture/SYSTEM_DESIGN.md) for
> the current architecture.

## Purpose (DRAFT)

MedGraph is a portfolio project that models an invented medical-device
field-service world as a validated knowledge graph. Synthetic operational data
(hospital sites, product systems, parts, work orders, incidents, engineers) is
generated and stored in Snowflake, mapped onto a formal RDF/OWL ontology with
SHACL constraints, and materialized as a queryable graph. A typed, read-only
agent tool layer exposes that graph so questions like "which parts and
procedures resolved similar incidents at comparable sites?" can be answered
safely and traceably. All data is synthetic.

## Planned stack (DRAFT)

| Layer            | Choice (planned)                                                   |
| ---------------- | ------------------------------------------------------------------ |
| Backend          | Python + FastAPI                                                   |
| Data             | Snowflake for synthetic data and a materialized knowledge graph    |
| Ontology         | RDF/OWL + SHACL via rdflib / pySHACL                               |
| Agent tools      | Typed, read-only tool layer over the graph                         |
| Frontend         | Lean web frontend                                                  |
| Deployment       | Cloud deploy, at the end of the project                            |

## Domain model (draft)

- **Department**: an organizational unit within a hospital site
- **ProductSystem**: an installed medical-device system
- **Part**: a replaceable component of a product system
- **ServiceProcedure**: a documented maintenance or repair procedure
- **FieldServiceEngineer**: a technician who performs service work
- **HospitalSite**: a customer location where systems are installed
- **WorkOrder**: a unit of service work against a system at a site
- **KnowledgeArticle**: reusable troubleshooting or how-to guidance
- **Incident**: a reported fault or failure event

All classes, relationships, and constraints are DRAFT and subject to change.
