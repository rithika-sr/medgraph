"""Thin read-only repository over the MedGraph Snowflake tables.

Rules:
- Connects as the SELECT-only role SNOWFLAKE_API_ROLE (default
  MEDGRAPH_READER, see snowflake/setup/003_api_reader_role.sql) with
  secondary roles disabled, so writes are refused by Snowflake itself, not
  only by this code.
- SELECT only: every statement goes through ``_select``, which refuses
  anything else.
- The source is chosen once by MEDGRAPH_SOURCE (see medgraph.reconcile):
  ``snowflake`` (default) or ``offline``, an in-memory SQLite copy of the
  seed-42 rows behind the same SQL. There is no automatic fallback between
  them.
- Values are always bound with qmark ``?`` placeholders. The only text
  interpolated into SQL is table/column identifiers taken from the constant
  ``CLASSES`` mapping below, after the class name has been validated.
"""

from __future__ import annotations

import contextvars
import os
from dataclasses import dataclass, field
from typing import Any

from snowflake.connector import SnowflakeConnection

from medgraph.snowflake_client import connect, run_query

RELATIONSHIPS_TABLE = "MEDGRAPH_DB.ONTOLOGY.ENTITY_RELATIONSHIPS"
MAX_LIMIT = 500
DEFAULT_API_ROLE = "MEDGRAPH_READER"


def api_role() -> str:
    """Snowflake role for API connections: SNOWFLAKE_API_ROLE or MEDGRAPH_READER."""
    return os.environ.get("SNOWFLAKE_API_ROLE", "").strip() or DEFAULT_API_ROLE


def open_api_connection() -> SnowflakeConnection:
    """Connect as the read-only role with secondary roles disabled.

    Accounts default to DEFAULT_SECONDARY_ROLES = ('ALL'), which lets a session
    use the privileges of every role the user holds (e.g. ACCOUNTADMIN) for
    DML, regardless of the primary role. Disabling them makes the primary
    read-only role the only source of privileges. If that fails, the
    connection is closed and the error propagates: never fall back.
    """
    conn = connect(role=api_role())
    try:
        run_query("USE SECONDARY ROLES NONE", conn=conn)
    except Exception:
        conn.close()
        raise
    return conn


@dataclass(frozen=True)
class ClassInfo:
    """How one ontology class maps onto its Snowflake table."""

    table: str
    id_column: str
    label_column: str | None  # None: no human label, the id is used
    # outgoing FKs: (column, ontology property CURIE, target class)
    foreign_keys: tuple[tuple[str, str, str], ...] = field(default_factory=tuple)


CLASSES: dict[str, ClassInfo] = {
    "Department": ClassInfo("MEDGRAPH_DB.CORE.DEPARTMENTS", "department_id", "name"),
    "HospitalSite": ClassInfo("MEDGRAPH_DB.CORE.HOSPITAL_SITES", "site_id", "name"),
    "FieldServiceEngineer": ClassInfo(
        "MEDGRAPH_DB.CORE.FIELD_SERVICE_ENGINEERS", "engineer_id", "name",
        (("employed_by_department_id", "med:employedBy", "Department"),),
    ),
    "ProductSystem": ClassInfo(
        "MEDGRAPH_DB.CORE.PRODUCT_SYSTEMS", "system_id", "model_name",
        (("installed_at_site_id", "med:installedAt", "HospitalSite"),),
    ),
    "Part": ClassInfo(
        "MEDGRAPH_DB.CORE.PARTS", "part_id", "name",
        (("part_of_system_id", "med:partOf", "ProductSystem"),),
    ),
    "ServiceProcedure": ClassInfo("MEDGRAPH_DB.CORE.SERVICE_PROCEDURES", "procedure_id", "title"),
    "KnowledgeArticle": ClassInfo("MEDGRAPH_DB.CORE.KNOWLEDGE_ARTICLES", "article_id", "title"),
    "Incident": ClassInfo("MEDGRAPH_DB.CORE.INCIDENTS", "incident_id", "title"),
    "WorkOrder": ClassInfo(
        "MEDGRAPH_DB.CORE.WORK_ORDERS", "work_order_id", None,
        (("assigned_to_engineer_id", "med:assignedTo", "FieldServiceEngineer"),
         ("addresses_incident_id", "med:addresses", "Incident")),
    ),
}

# Polymorphic FK: INCIDENTS.affects_equipment_id points at a Part or a ProductSystem.
AFFECTS_COLUMN = "affects_equipment_id"
AFFECTS_CLASS_COLUMN = "affects_equipment_class"
AFFECTS_TARGETS = ("Part", "ProductSystem")

EDGE_PREDICATES = {
    "DEPENDS_ON": "med:dependsOn",
    "SUPERSEDES": "med:supersedes",
    "DOCUMENTS": "med:documents",
    "APPLIES_TO": "med:appliesTo",
}


class UnknownClassError(ValueError):
    """Raised for a class name that is not in the ontology mapping."""


def class_info(class_name: str) -> ClassInfo:
    """Table mapping for an ontology class. Raises UnknownClassError."""
    try:
        return CLASSES[class_name]
    except KeyError:
        raise UnknownClassError(
            f"Unknown class '{class_name}'. Expected one of: {', '.join(CLASSES)}"
        ) from None


# Request-scoped counters (an agent request sets them; nothing else reads them).
QUERY_COUNTER: contextvars.ContextVar[dict[str, int] | None] = contextvars.ContextVar("medgraph_queries",
                                                                                      default=None)


def _count(key: str) -> None:
    counter = QUERY_COUNTER.get()
    if counter is not None:
        counter[key] = counter.get(key, 0) + 1


def _select(sql: str, params: tuple = (), *, conn: SnowflakeConnection) -> list[dict[str, Any]]:
    """Run a read-only statement and return rows with lower-case keys."""
    if not sql.lstrip().upper().startswith("SELECT"):
        raise ValueError("repository only runs SELECT statements")
    _count("source_queries")
    rows = run_query(sql, params, conn=conn)
    return [{k.lower(): v for k, v in row.items()} for row in rows]


def _label_expr(info: ClassInfo) -> str:
    return info.label_column or info.id_column


def _clamp(limit: int) -> int:
    return max(1, min(int(limit), MAX_LIMIT))


_offline_connection = None


def open_source_connection():
    """A connection to the configured source: read-only Snowflake, or the shared offline copy."""
    global _offline_connection
    from medgraph.reconcile import configured_source

    _count("source_connections")
    if configured_source() == "snowflake":
        return open_api_connection()
    if _offline_connection is None:
        from medgraph.offline_db import SnapshotConnection

        _offline_connection = SnapshotConnection(42)
    return _offline_connection  # close() is a no-op


def _with_conn(func):
    """Open a read-only-role connection for the call unless ``conn`` is passed."""

    def wrapper(*args, conn: SnowflakeConnection | None = None, **kwargs):
        if conn is not None:
            return func(*args, conn=conn, **kwargs)
        own = open_source_connection()
        try:
            return func(*args, conn=own, **kwargs)
        finally:
            own.close()

    wrapper.__name__ = func.__name__
    wrapper.__doc__ = func.__doc__
    return wrapper


@_with_conn
def list_entities(class_name: str, limit: int = 50, *, conn: SnowflakeConnection) -> list[dict]:
    """Return up to ``limit`` rows of ``class_name`` as {id, class, label}, ordered by id."""
    info = class_info(class_name)
    sql = (
        f"SELECT {info.id_column} AS id, {_label_expr(info)} AS label "
        f"FROM {info.table} ORDER BY {info.id_column} LIMIT ?"
    )
    return [
        {"id": r["id"], "class": class_name, "label": r["label"]}
        for r in _select(sql, (_clamp(limit),), conn=conn)
    ]


@_with_conn
def get_entity(class_name: str, entity_id: str, *, conn: SnowflakeConnection) -> dict | None:
    """Return {entity, relationships} or None if the entity does not exist.

    Relationships cover outgoing FKs, incoming FKs from other tables, the
    polymorphic incident ``affects`` link, and ENTITY_RELATIONSHIPS edges where
    the entity is source or target.
    """
    info = class_info(class_name)
    rows = _select(f"SELECT * FROM {info.table} WHERE {info.id_column} = ?", (entity_id,), conn=conn)
    if not rows:
        return None
    entity = rows[0]
    rels: list[dict[str, Any]] = []

    # Outgoing FKs on this row
    for column, predicate, target_class in info.foreign_keys:
        rels.append({"direction": "outgoing", "predicate": predicate,
                     "class": target_class, "id": entity[column]})
    if class_name == "Incident":
        rels.append({"direction": "outgoing", "predicate": "med:affects",
                     "class": entity[AFFECTS_CLASS_COLUMN], "id": entity[AFFECTS_COLUMN]})

    # Incoming FKs from other tables
    for other_name, other in CLASSES.items():
        for column, predicate, target_class in other.foreign_keys:
            if target_class != class_name:
                continue
            for r in _select(
                f"SELECT {other.id_column} AS id FROM {other.table} "
                f"WHERE {column} = ? ORDER BY {other.id_column}",
                (entity_id,), conn=conn,
            ):
                rels.append({"direction": "incoming", "predicate": predicate,
                             "class": other_name, "id": r["id"]})
    if class_name in AFFECTS_TARGETS:
        incidents = CLASSES["Incident"]
        for r in _select(
            f"SELECT {incidents.id_column} AS id FROM {incidents.table} "
            f"WHERE {AFFECTS_COLUMN} = ? AND {AFFECTS_CLASS_COLUMN} = ? "
            f"ORDER BY {incidents.id_column}",
            (entity_id, class_name), conn=conn,
        ):
            rels.append({"direction": "incoming", "predicate": "med:affects",
                         "class": "Incident", "id": r["id"]})

    # Edge-table relationships
    for r in _select(
        f"SELECT source_id, source_class, relationship_code, target_id, target_class "
        f"FROM {RELATIONSHIPS_TABLE} "
        f"WHERE (source_id = ? AND source_class = ?) OR (target_id = ? AND target_class = ?) "
        f"ORDER BY relationship_code, source_id, target_id",
        (entity_id, class_name, entity_id, class_name), conn=conn,
    ):
        outgoing = r["source_id"] == entity_id and r["source_class"] == class_name
        rels.append({
            "direction": "outgoing" if outgoing else "incoming",
            "predicate": EDGE_PREDICATES[r["relationship_code"]],
            "class": r["target_class"] if outgoing else r["source_class"],
            "id": r["target_id"] if outgoing else r["source_id"],
        })

    return {"entity": {"id": entity_id, "class": class_name, **entity}, "relationships": rels}


def _escape_like(text: str) -> str:
    """Escape LIKE wildcards so user text matches literally (ESCAPE '!')."""
    return text.replace("!", "!!").replace("%", "!%").replace("_", "!_")


@_with_conn
def search(q: str, limit: int = 25, *, conn: SnowflakeConnection) -> list[dict]:
    """Case-insensitive substring match on labelled tables -> [{id, class, label}]."""
    pattern = f"%{_escape_like(q)}%"
    labelled = [(name, info) for name, info in CLASSES.items() if info.label_column]
    parts = [
        f"SELECT {info.id_column} AS id, '{name}' AS class, {info.label_column} AS label "
        f"FROM {info.table} WHERE {info.label_column} ILIKE ? ESCAPE '!'"
        for name, info in labelled
    ]
    sql = "SELECT id, class, label FROM (" + " UNION ALL ".join(parts) + ") ORDER BY class, id LIMIT ?"
    params = tuple(pattern for _ in labelled) + (_clamp(limit),)
    return [{"id": r["id"], "class": r["class"], "label": r["label"]}
            for r in _select(sql, params, conn=conn)]
