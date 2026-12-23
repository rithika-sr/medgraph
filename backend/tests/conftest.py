"""Shared pytest hooks for the MedGraph backend tests."""

import os
from collections import Counter

# Offline tests read the in-memory SQLite copy of the seed-42 rows through the same
# SQL as Snowflake. The live suite (MEDGRAPH_SNOWFLAKE_IT=1) reads Snowflake.
if os.environ.get("MEDGRAPH_SNOWFLAKE_IT") != "1":
    os.environ.setdefault("MEDGRAPH_SOURCE", "offline")


def pytest_terminal_summary(terminalreporter):
    """Print the asserted-vs-inferred triple split at the end of every run."""
    from medgraph.graph.build_graph import build_asserted_graph
    from medgraph.graph.reasoner import load_ontology, reason
    from medgraph.synthetic_data import generate_dataset

    asserted = build_asserted_graph(generate_dataset(seed=42))
    inferred, proofs = reason(asserted, load_ontology())
    by_rule = Counter(p["rule"] for p in proofs)
    terminalreporter.section("MedGraph knowledge graph (seed 42)")
    terminalreporter.write_line(f"asserted triples: {len(asserted)}")
    terminalreporter.write_line(
        f"inferred triples: {len(inferred)}  "
        f"(R1 transitive {by_rule['R1']}, R2 inverse {by_rule['R2']}, R3 subclass {by_rule['R3']})"
    )
