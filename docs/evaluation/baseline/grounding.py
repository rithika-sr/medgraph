"""Show answers the ID-only grounding check accepts although the tool results do not support them.

Run from backend/:  uv run python ../docs/evaluation/baseline/grounding.py
"""
from medgraph.agent.agent import _grounding
from medgraph.agent.tools import get_tool

def run(name, raw):
    t = get_tool(name); a = t.parse(raw)
    return {"tool": name, "args": a.model_dump(), "result": t.run(a)}

rel = run("get_relationship", '{"class_name":"Part","entity_id":"PART-0004","predicate":"med:dependsOn","direction":"both"}')
missing = run("get_entity", '{"class_name":"ProductSystem","entity_id":"SYS-999"}')
print("SYS-999 lookup result:", missing["result"])
cases = [
    ("reversed direction", [rel], "PART-0002 is a dependency of PART-0004."),  # truth: PART-0002 depends on PART-0004
    ("wrong predicate", [rel], "PART-0004 is part of PART-0005."),
    ("invented attribute", [rel], "PART-0004 has critical criticality and was replaced in 2025."),
    ("no IDs at all", [rel], "The collimator assembly depends on the X-ray tube and is installed in Quillbrook."),
    ("ID echoed by a not-found result", [missing], "SYS-999 is a CT scanner installed at a regional hospital."),
    ("invented count", [rel], "PART-0004 has 7 dependencies."),
    ("correct", [rel], "PART-0004 depends on PART-0005 and, by R1, on PART-0001."),
    ("invented ID (caught)", [rel], "PART-0004 depends on PART-0042."),
]
for label, trace, answer in cases:
    print(f"{'REJECTED' if _grounding(answer, trace) else 'accepted':9} {label:32} {answer}")
