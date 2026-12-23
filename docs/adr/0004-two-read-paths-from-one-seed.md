# ADR 0004: Two read paths from one seeded generator

- Status: Superseded by [ADR 0005](0005-canonical-source-and-verified-graph.md) (Mission 02)
- Recorded: 2026-12-23, after the fact.

## Context

Entity records live in Snowflake, which is where a field-service system of
record would keep them. The reasoner needs the same records as RDF. Reading
every table back from Snowflake to build the graph would make the reasoning
routes depend on the warehouse being reachable and would cost credits on every
API start.

## Decision

- Entity and search routes, and three agent tools, read Snowflake through
  `repository.py` with a read-only role.
- The knowledge graph is built in the API process from
  `generate_dataset(seed=42)`, the same generator that `load_snowflake` loads,
  and cached for the life of the process.

## Consequences

- `/reason` and the two graph tools work without Snowflake, and the graph is
  identical on every start.
- Snowflake and the graph agree only because both come from the same
  deterministic generator. A change made directly in Snowflake does not reach
  the graph. This is stated in the README and the system design.
- Tests can exercise the reasoner and the graph tools offline.

## Alternatives considered

- **Build the graph from Snowflake at startup.** Keeps one source of truth, at
  the cost of a warehouse dependency and query time on every start.
- **Store triples in Snowflake.** Possible with the existing
  `ONTOLOGY.ENTITY_RELATIONSHIPS` table, but the reasoner would still need an
  in-memory graph, so it would add a load step without removing one.
