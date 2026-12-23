"""Build the ASSERTED MedGraph knowledge graph from the synthetic dataset.

Pure: takes the dict returned by ``generate_dataset()``, returns an rdflib
Graph. No Snowflake I/O, no inference (no inverses, no superclass types).

Instance IRIs: https://medgraph.dev/id/<Class>/<id>
"""

from __future__ import annotations

from typing import Any

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD

MED = Namespace("https://medgraph.dev/ontology#")
ID_BASE = "https://medgraph.dev/id/"

# table -> (ontology class, primary-key column)
TABLE_CLASS = {
    "DEPARTMENTS": ("Department", "department_id"),
    "HOSPITAL_SITES": ("HospitalSite", "site_id"),
    "FIELD_SERVICE_ENGINEERS": ("FieldServiceEngineer", "engineer_id"),
    "PRODUCT_SYSTEMS": ("ProductSystem", "system_id"),
    "PARTS": ("Part", "part_id"),
    "SERVICE_PROCEDURES": ("ServiceProcedure", "procedure_id"),
    "KNOWLEDGE_ARTICLES": ("KnowledgeArticle", "article_id"),
    "INCIDENTS": ("Incident", "incident_id"),
    "WORK_ORDERS": ("WorkOrder", "work_order_id"),
}

# table -> [(column, property, xsd datatype or None)]
# String values (range xsd:string) are emitted as plain literals: in RDF 1.1 a
# plain literal IS an xsd:string, and it is what shapes.ttl's sh:in lists use.
# rdflib treats "x" and "x"^^xsd:string as different terms, so typing them
# explicitly would make every sh:in check fail.
DATATYPE_PROPERTIES = {
    "SERVICE_PROCEDURES": [("title", MED.title, None)],
    "KNOWLEDGE_ARTICLES": [("title", MED.title, None),
                           ("published_on", MED.publishedOn, XSD.date)],
    "PRODUCT_SYSTEMS": [("serial_number", MED.serialNumber, None)],
    "PARTS": [("criticality", MED.criticality, None)],
    "WORK_ORDERS": [("status", MED.status, None)],
    "INCIDENTS": [("severity", MED.severity, None)],
}

# table -> [(fk column, property, target class)]; asserted direction only
OBJECT_PROPERTIES = {
    "FIELD_SERVICE_ENGINEERS": [("employed_by_department_id", MED.employedBy, "Department")],
    "PRODUCT_SYSTEMS": [("installed_at_site_id", MED.installedAt, "HospitalSite")],
    "PARTS": [("part_of_system_id", MED.partOf, "ProductSystem")],
    "WORK_ORDERS": [("assigned_to_engineer_id", MED.assignedTo, "FieldServiceEngineer"),
                    ("addresses_incident_id", MED.addresses, "Incident")],
}

RELATIONSHIP_PROPERTIES = {
    "DEPENDS_ON": MED.dependsOn,
    "SUPERSEDES": MED.supersedes,
    "DOCUMENTS": MED.documents,
    "APPLIES_TO": MED.appliesTo,
}


def instance_iri(cls: str, identifier: str) -> URIRef:
    """IRI of an instance, e.g. instance_iri("Part", "PART-0001")."""
    return URIRef(f"{ID_BASE}{cls}/{identifier}")


def build_asserted_graph(dataset: dict[str, list[dict[str, Any]]]) -> Graph:
    """Return a new Graph holding only the facts asserted by ``dataset``."""
    g = Graph()
    g.bind("med", MED)
    g.bind("rdf", RDF)
    g.bind("rdfs", RDFS)
    g.bind("owl", OWL)
    g.bind("xsd", XSD)

    for table, (cls, pk) in TABLE_CLASS.items():
        for row in dataset[table]:
            subject = instance_iri(cls, row[pk])
            g.add((subject, RDF.type, MED[cls]))
            for column, prop, datatype in DATATYPE_PROPERTIES.get(table, []):
                g.add((subject, prop, Literal(row[column], datatype=datatype)))
            for column, prop, target_cls in OBJECT_PROPERTIES.get(table, []):
                g.add((subject, prop, instance_iri(target_cls, row[column])))

    # Incidents affect either a Part or a ProductSystem.
    for row in dataset["INCIDENTS"]:
        g.add((
            instance_iri("Incident", row["incident_id"]),
            MED.affects,
            instance_iri(row["affects_equipment_class"], row["affects_equipment_id"]),
        ))

    for row in dataset["ENTITY_RELATIONSHIPS"]:
        g.add((
            instance_iri(row["source_class"], row["source_id"]),
            RELATIONSHIP_PROPERTIES[row["relationship_code"]],
            instance_iri(row["target_class"], row["target_id"]),
        ))

    return g
