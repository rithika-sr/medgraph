"""Measure semantic consistency of generated relationships (seed 42).

Run from backend/:  uv run python ../docs/evaluation/baseline/consistency.py
"""
import collections, re, sys
from medgraph.synthetic_data import generate_dataset
d = generate_dataset(seed=int(sys.argv[1]) if len(sys.argv) > 1 else 42)
systems = {s["system_id"]: s for s in d["PRODUCT_SYSTEMS"]}
parts = {p["part_id"]: p for p in d["PARTS"]}
model_sys = {s["model_name"]: sid for sid, s in systems.items()}

def subject(title):
    """(system_id, part_id) an article title is about; part resolved by name within that system."""
    title = re.sub(r", revision \d+$", "", title)  # Mission 01 revision suffix
    model = title[title.rindex("(") + 1:-1]
    sid = model_sys[model]
    name = title[:title.rindex("(")].strip().lower()
    hits = [pid for pid, p in parts.items() if p["part_of_system_id"] == sid and name.endswith(p["name"].lower())]
    assert len(hits) == 1, title
    return sid, hits[0]

arts = {a["article_id"]: a for a in d["KNOWLEDGE_ARTICLES"]}
subj = {aid: subject(a["title"]) for aid, a in arts.items()}
rels = d["ENTITY_RELATIONSHIPS"]

def target_system(tid, cls):
    return tid if cls == "ProductSystem" else parts[tid]["part_of_system_id"]

print("== DOCUMENTS (article -> equipment)")
c = collections.Counter(); examples = []
for r in rels:
    if r["relationship_code"] != "DOCUMENTS": continue
    s_sys, s_part = subj[r["source_id"]]
    t_sys = target_system(r["target_id"], r["target_class"])
    if r["target_id"] in (s_part, s_sys): k = "exact (subject part or its system)"
    elif t_sys == s_sys: k = "same system, other part"
    else: k = "different system"
    c[k] += 1
    if k == "different system" and len(examples) < 4:
        tname = systems[r["target_id"]]["model_name"] if r["target_class"] == "ProductSystem" else f'{parts[r["target_id"]]["name"]} ({systems[t_sys]["model_name"]})'
        examples.append(f'  {r["source_id"]} "{arts[r["source_id"]]["title"]}" -> {r["target_id"]} {tname}')
total = sum(c.values())
for k, v in c.most_common(): print(f"  {k}: {v}/{total}")
# audit-style check: does the article title name the target's model (system) or the target part?
title_ok = sum(1 for r in rels if r["relationship_code"] == "DOCUMENTS" and (
    systems[target_system(r["target_id"], r["target_class"])]["model_name"] in arts[r["source_id"]]["title"]))
print(f"  title names the target's product model: {title_ok}/{total}")
print("\n".join(examples))
covered = {r["source_id"] for r in rels if r["relationship_code"] == "DOCUMENTS"}
print(f"  articles with no DOCUMENTS edge: {len(arts) - len(covered)}/{len(arts)}")
print(f"  articles with no edge to their own subject part or system: "
      f"{sum(1 for a in arts if not any(r['relationship_code']=='DOCUMENTS' and r['source_id']==a and r['target_id'] in subj[a] for r in rels))}/{len(arts)}")

print("== SUPERSEDES (newer article -> older)")
c = collections.Counter()
for r in rels:
    if r["relationship_code"] != "SUPERSEDES": continue
    a, b = subj[r["source_id"]], subj[r["target_id"]]
    c["same subject part" if a[1] == b[1] else "same system" if a[0] == b[0] else "different system"] += 1
    assert arts[r["source_id"]]["published_on"] > arts[r["target_id"]]["published_on"]
for k, v in c.most_common(): print(f"  {k}: {v}/{sum(c.values())}")
print("  date order newer->older: all hold")

print("== INCIDENTS")
c = collections.Counter()
for i in d["INCIDENTS"]:
    c[i["affects_equipment_class"]] += 1
print("  by target class:", dict(c))

print("== SERVICE_PROCEDURES")
print(f"  procedures: {len(d['SERVICE_PROCEDURES'])}; relationships touching a procedure: "
      f"{sum(1 for r in rels if 'PROC' in r['source_id'] or 'PROC' in r['target_id'])}")
procs = {p["procedure_id"]: p for p in d["SERVICE_PROCEDURES"]}
named = sum(1 for r in rels if r["relationship_code"] == "APPLIES_TO"
            and procs[r["source_id"]]["title"].lower().endswith(
                f'{parts[r["target_id"]]["name"].lower()} on {systems[parts[r["target_id"]]["part_of_system_id"]]["model_name"].lower()}'))
print(f"  APPLIES_TO edges whose target is the part and system named in the title: {named}")

print("== WORK ORDERS vs departments")
eng_dept = {e["engineer_id"]: e["employed_by_department_id"] for e in d["FIELD_SERVICE_ENGINEERS"]}
depts = collections.Counter(eng_dept[w["assigned_to_engineer_id"]] for w in d["WORK_ORDERS"])
print("  work orders per engineer department:", dict(sorted(depts.items())))

print("== DEPENDS_ON")
c = collections.Counter(parts[r["source_id"]]["part_of_system_id"] == parts[r["target_id"]]["part_of_system_id"] for r in rels if r["relationship_code"] == "DEPENDS_ON")
print("  same-system edges:", dict(c))
