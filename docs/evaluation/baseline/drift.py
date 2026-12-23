"""Read-only: compare Snowflake contents with generate_dataset(42) (what the graph is built from).

Run from backend/:  uv run python ../docs/evaluation/baseline/drift.py
"""
import hashlib, json
from medgraph.api import repository
from medgraph.synthetic_data import generate_dataset
d = generate_dataset(42)
def fp(rows): return hashlib.sha256(json.dumps(sorted(rows), default=str).encode()).hexdigest()[:12]
gen_rel = [(r["source_id"], r["relationship_code"], r["target_id"]) for r in d["ENTITY_RELATIONSHIPS"]]
conn = repository.open_api_connection()
try:
    rows = repository._select(f"SELECT source_id, relationship_code, target_id FROM {repository.RELATIONSHIPS_TABLE}", conn=conn)
    sf_rel = [(r["source_id"], r["relationship_code"], r["target_id"]) for r in rows]
    print("relationships  generator", len(gen_rel), fp(gen_rel), " snowflake", len(sf_rel), fp(sf_rel))
    a = repository._select("SELECT article_id, title FROM MEDGRAPH_DB.CORE.KNOWLEDGE_ARTICLES", conn=conn)
    sf_a = [(r["article_id"], r["title"]) for r in a]
    gen_a = [(x["article_id"], x["title"]) for x in d["KNOWLEDGE_ARTICLES"]]
    print("articles       generator", len(gen_a), fp(gen_a), " snowflake", len(sf_a), fp(sf_a))
finally:
    conn.close()
