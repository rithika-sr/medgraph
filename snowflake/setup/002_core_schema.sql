-- MedGraph core tables (synthetic data only).
-- Idempotent: every statement is CREATE ... IF NOT EXISTS, never CREATE OR REPLACE.
-- Comments contain no semicolons, so a split-on-semicolon runner is safe.
-- Foreign keys are declared for documentation. Snowflake does not enforce them.

CREATE SCHEMA IF NOT EXISTS MEDGRAPH_DB.ONTOLOGY;

CREATE TABLE IF NOT EXISTS MEDGRAPH_DB.CORE.DEPARTMENTS (
    department_id VARCHAR NOT NULL,
    name          VARCHAR NOT NULL,
    CONSTRAINT pk_departments PRIMARY KEY (department_id)
);

CREATE TABLE IF NOT EXISTS MEDGRAPH_DB.CORE.HOSPITAL_SITES (
    site_id VARCHAR NOT NULL,
    name    VARCHAR NOT NULL,
    city    VARCHAR,
    region  VARCHAR,
    CONSTRAINT pk_hospital_sites PRIMARY KEY (site_id)
);

CREATE TABLE IF NOT EXISTS MEDGRAPH_DB.CORE.FIELD_SERVICE_ENGINEERS (
    engineer_id               VARCHAR NOT NULL,
    name                      VARCHAR NOT NULL,
    employed_by_department_id VARCHAR NOT NULL,
    CONSTRAINT pk_field_service_engineers PRIMARY KEY (engineer_id),
    CONSTRAINT fk_fse_department FOREIGN KEY (employed_by_department_id)
        REFERENCES MEDGRAPH_DB.CORE.DEPARTMENTS (department_id)
);

CREATE TABLE IF NOT EXISTS MEDGRAPH_DB.CORE.PRODUCT_SYSTEMS (
    system_id            VARCHAR NOT NULL,
    model_name           VARCHAR NOT NULL,
    serial_number        VARCHAR NOT NULL,
    installed_at_site_id VARCHAR NOT NULL,
    CONSTRAINT pk_product_systems PRIMARY KEY (system_id),
    CONSTRAINT fk_system_site FOREIGN KEY (installed_at_site_id)
        REFERENCES MEDGRAPH_DB.CORE.HOSPITAL_SITES (site_id)
);

CREATE TABLE IF NOT EXISTS MEDGRAPH_DB.CORE.PARTS (
    part_id           VARCHAR NOT NULL,
    name              VARCHAR NOT NULL,
    criticality       VARCHAR,
    part_of_system_id VARCHAR NOT NULL,
    CONSTRAINT pk_parts PRIMARY KEY (part_id),
    CONSTRAINT fk_part_system FOREIGN KEY (part_of_system_id)
        REFERENCES MEDGRAPH_DB.CORE.PRODUCT_SYSTEMS (system_id)
);

CREATE TABLE IF NOT EXISTS MEDGRAPH_DB.CORE.SERVICE_PROCEDURES (
    procedure_id VARCHAR NOT NULL,
    title        VARCHAR NOT NULL,
    body_text    VARCHAR,
    CONSTRAINT pk_service_procedures PRIMARY KEY (procedure_id)
);

CREATE TABLE IF NOT EXISTS MEDGRAPH_DB.CORE.KNOWLEDGE_ARTICLES (
    article_id   VARCHAR NOT NULL,
    title        VARCHAR NOT NULL,
    body_text    VARCHAR,
    published_on DATE,
    CONSTRAINT pk_knowledge_articles PRIMARY KEY (article_id)
);

-- affects_equipment_id points at PRODUCT_SYSTEMS or PARTS depending on
-- affects_equipment_class (ProductSystem or Part), so it has no single FK.
CREATE TABLE IF NOT EXISTS MEDGRAPH_DB.CORE.INCIDENTS (
    incident_id             VARCHAR NOT NULL,
    title                   VARCHAR NOT NULL,
    severity                VARCHAR NOT NULL,
    affects_equipment_id    VARCHAR NOT NULL,
    affects_equipment_class VARCHAR NOT NULL,
    created_at              TIMESTAMP_NTZ NOT NULL,
    CONSTRAINT pk_incidents PRIMARY KEY (incident_id)
);

CREATE TABLE IF NOT EXISTS MEDGRAPH_DB.CORE.WORK_ORDERS (
    work_order_id           VARCHAR NOT NULL,
    status                  VARCHAR NOT NULL,
    assigned_to_engineer_id VARCHAR NOT NULL,
    addresses_incident_id   VARCHAR NOT NULL,
    created_at              TIMESTAMP_NTZ NOT NULL,
    CONSTRAINT pk_work_orders PRIMARY KEY (work_order_id),
    CONSTRAINT fk_wo_engineer FOREIGN KEY (assigned_to_engineer_id)
        REFERENCES MEDGRAPH_DB.CORE.FIELD_SERVICE_ENGINEERS (engineer_id),
    CONSTRAINT fk_wo_incident FOREIGN KEY (addresses_incident_id)
        REFERENCES MEDGRAPH_DB.CORE.INCIDENTS (incident_id)
);

-- Typed edges that are not plain foreign keys: DEPENDS_ON, SUPERSEDES, DOCUMENTS.
CREATE TABLE IF NOT EXISTS MEDGRAPH_DB.ONTOLOGY.ENTITY_RELATIONSHIPS (
    source_id         VARCHAR NOT NULL,
    source_class      VARCHAR NOT NULL,
    relationship_code VARCHAR NOT NULL,
    target_id         VARCHAR NOT NULL,
    target_class      VARCHAR NOT NULL
);
