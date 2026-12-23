"""Generate the MedGraph architecture diagrams as SVG.

    python3 docs/architecture/diagrams/source/diagrams.py

Writes one .svg per diagram into docs/architecture/diagrams/. Standard library
only. Every label in these diagrams was checked against the source code; if
the code changes, change the label here and regenerate.
"""

from __future__ import annotations

from pathlib import Path

from svg import FAINT, MUTED, TEAL, Svg

OUT = Path(__file__).resolve().parent.parent


# 1. System context (C4 level 1) ---------------------------------------------
def system_context() -> Svg:
    s = Svg(1220, 640, "MedGraph system context",
            "A reviewer uses MedGraph in a browser. MedGraph reads synthetic data from Snowflake, "
            "calls a local LLM endpoint, and its static build is hosted on Vercel.")
    s.heading("System context", "Who uses MedGraph and which external systems it depends on. C4 level 1.")

    s.box(40, 170, 230, 72, "Reviewer", ["Uses a web browser"], kind="person")
    s.box(40, 430, 230, 72, "Developer", ["Runs the stack locally"], kind="person")
    s.box(440, 200, 340, 210, "MedGraph", [
        "Web app, API, RDF knowledge graph",
        "with a rule reasoner, and an agent",
        "that answers only from tool results.",
        "",
        "All data is synthetic (seed 42).",
    ], tag="Software system")
    s.box(950, 110, 240, 120, "Snowflake", [
        "Warehouse holding the 9 entity",
        "tables and the relationship table.",
        "Loaded by the developer.",
    ], tag="External system", kind="external")
    s.box(950, 290, 240, 110, "LLM endpoint", [
        "Ollama serving qwen2.5:7b",
        "through an OpenAI-compatible API.",
    ], tag="External, local", kind="external")
    s.box(950, 460, 240, 110, "Vercel", [
        "Hosts the static build:",
        "pages plus snapshot JSON.",
    ], tag="External system", kind="external")

    s.arrow([(270, 206), (440, 262)], "Explores, searches,\nasks questions")
    s.arrow([(270, 466), (440, 360)], "Runs locally and\nregenerates the snapshot")
    s.arrow([(780, 250), (950, 172)], "Reads with SQL\n(MEDGRAPH_READER)")
    s.arrow([(780, 320), (950, 345)], "Chat completions\nwith tool schemas")
    s.arrow([(780, 385), (950, 515)], "Static build\nhosted on", dash=True)
    s.note(40, 606, ["Solid arrows are runtime calls. The dashed arrow is a deployment relationship: the hosted "
                     "demo has no API, database, or model behind it."])
    return s


# 2. Containers (C4 level 2) ---------------------------------------------------
def containers() -> Svg:
    s = Svg(1360, 760, "MedGraph containers",
            "Inside MedGraph: a Next.js web app, a FastAPI service with an agent, a repository and an "
            "in-memory knowledge graph built from verified source rows, plus a snapshot generator.")
    s.heading("Containers and components", "The deployable parts and the main components inside the API process.")

    s.box(40, 330, 200, 64, "Browser", [], kind="person")
    s.boundary(290, 100, 760, 590, "MedGraph", "web/ and backend/ in one repository")
    s.boundary(310, 300, 720, 360, "API process", "Python 3.14")

    s.box(330, 150, 300, 120, "Web app", [
        "Next.js 16, React 19, Tailwind 4",
        "Explore, search, entity, agent,",
        "and how-it-works pages",
    ], tag="Container")
    s.box(710, 150, 300, 120, "Static snapshot", [
        "web/public/snapshot, 519 JSON files",
        "Seed-42 data, graph totals, and",
        "3 recorded agent runs",
    ], tag="Data store", kind="store")
    s.box(330, 340, 300, 110, "FastAPI service", [
        "/entities  /search  /reason  /agent",
        "503 unless the source is verified",
        "/health  /ready   (port 8000)",
    ], tag="Container")
    s.box(710, 340, 300, 110, "Agent", [
        "OpenAI SDK, at most 6 steps",
        "5 typed read-only tools",
        "Grounding check on the answer",
    ], tag="Component")
    s.box(330, 510, 300, 130, "Knowledge graph + reasoner", [
        "rdflib, built at startup from the",
        "verified source rows and the",
        "ontology. Serves /reason and 2 tools.",
    ], tag="Component")
    s.box(710, 510, 300, 130, "Repository", [
        "Bound-parameter SELECT on the one",
        "selected source (Snowflake or the",
        "offline copy). /entities, /search, 3 tools.",
    ], tag="Component")
    s.box(1110, 150, 210, 120, "Snapshot generator", [
        "python -m medgraph.snapshot",
        "Runs the real GET routes",
        "on the verified offline source",
    ], tag="Build-time CLI")
    s.box(1110, 300, 210, 110, "LLM endpoint", ["Ollama, qwen2.5:7b", "OpenAI-compatible"],
          tag="External", kind="external")
    s.box(1110, 510, 210, 120, "Snowflake", ["MEDGRAPH_DB", "CORE and ONTOLOGY", "schemas"],
          tag="External", kind="external")

    s.arrow([(240, 350), (330, 220)], "HTTPS", at=0.45)
    s.arrow([(240, 372), (330, 395)], "JSON\n(live)", at=0.5)
    s.arrow([(630, 210), (710, 210)], "static\nmode", dash=True)
    s.arrow([(630, 395), (710, 395)], "POST\n/agent")
    s.arrow([(430, 450), (430, 510)])
    s.arrow([(920, 450), (920, 510)])
    s.arrow([(600, 450), (600, 480), (680, 480), (680, 600), (710, 600)])
    s.arrow([(740, 450), (740, 470), (660, 470), (660, 560), (630, 560)])
    s.arrow([(1010, 380), (1110, 355)], "chat\ncompletions")
    s.arrow([(1010, 575), (1110, 570)], "SQL\nSELECT")
    s.arrow([(1110, 210), (1010, 210)], "writes,\ncommitted")
    s.note(40, 730, ["Live mode: the browser calls the API directly (CORS allows http://localhost:3000 only). "
                     "Static mode: the browser reads the snapshot files and no API exists."])
    return s


# 3. Data and knowledge lifecycle ----------------------------------------------
def lifecycle() -> Svg:
    s = Svg(1420, 800, "MedGraph data and knowledge lifecycle",
            "One seeded generator produces the rows and a committed expected manifest. At startup the API "
            "reads one selected source, checks every row against the manifest, and builds the graph from "
            "those same rows. Knowledge routes serve only when that check passes.")
    s.heading("Data and knowledge lifecycle",
              "One source at a time, verified against a committed manifest before anything is served.")

    s.box(40, 300, 230, 130, "generate_dataset(42)", [
        "synthetic_data.py",
        "254 entities in 9 tables",
        "plus relationship rows",
    ], tag="Source")

    lanes = [(120, "Build time: load the warehouse (separately authorized), write the expected manifest"),
             (300, "API startup"),
             (480, "Serving: decided by readiness"),
             (650, "Snapshot: the same check, on the offline source")]
    for y, label in lanes:
        s.text(330, y - 14, label.upper(), size=10, fill=FAINT, weight=600)

    # build time
    s.box(330, 120, 220, 90, "load_snowflake", ["Runs 002 DDL, then", "TRUNCATE and INSERT"])
    s.box(610, 120, 240, 90, "Snowflake tables", ["CORE: 9 entity tables", "ONTOLOGY.ENTITY_RELATIONSHIPS"],
          kind="store")
    s.box(910, 120, 210, 90, "manifest --write", ["Row digests, graph and", "ontology fingerprints"])
    s.box(1180, 120, 200, 90, "Expected manifest", ["data/manifests/", "medgraph-v1-seed42.json"],
          kind="store", accent=True)
    s.arrow([(550, 165), (610, 165)])
    s.arrow([(1120, 165), (1180, 165)])

    # startup
    s.box(330, 300, 220, 100, "Selected source", ["MEDGRAPH_SOURCE: snowflake", "or offline (SQLite copy)"],
          kind="store")
    s.box(610, 300, 240, 100, "reconcile.verify", ["SELECT every table, compare", "each row with the manifest"])
    s.box(910, 300, 210, 100, "Graph + reasoner", ["Built from the same rows;", "graph fingerprint checked"])
    s.box(1180, 300, 200, 100, "Readiness", ["ready, mismatch,", "unavailable, unverified"], accent=True)
    s.arrow([(550, 350), (610, 350)])
    s.arrow([(850, 350), (910, 350)], "only if\nrows match", at=0.5)
    s.arrow([(1120, 350), (1180, 350)])
    s.arrow([(680, 210), (680, 250), (500, 250), (500, 300)], "read-only role", at=0.35)
    s.arrow([(1280, 210), (1280, 260), (790, 260), (790, 300)], "expected identity", dash=True, at=0.3)

    # serving
    s.box(330, 480, 220, 100, "Knowledge routes", ["/entities  /search", "/reason  /agent"])
    s.box(610, 480, 240, 100, "Ready", ["Serve the verified source", "and the graph built from it"],
          accent=True)
    s.box(910, 480, 210, 100, "Not ready", ["503, no fallback to", "another source"])
    s.box(1180, 480, 200, 100, "/health and /ready", ["Liveness: always 200", "Readiness: status, why"])
    s.arrow([(550, 515), (610, 515)])
    s.arrow([(550, 555), (580, 555), (580, 595), (1015, 595), (1015, 580)])
    s.arrow([(1280, 400), (1280, 480)])

    # snapshot
    s.box(330, 650, 220, 90, "medgraph.snapshot", ["Selects offline, then", "requires ready"])
    s.box(610, 650, 240, 90, "Real API routes", ["FastAPI TestClient", "GET only"])
    s.box(910, 650, 210, 90, "Snapshot JSON", ["519 files; manifest.json", "names the dataset"], kind="store")
    s.box(1180, 650, 200, 90, "Recorded agent runs", ["Recorded only from a", "ready API, with identity"],
          kind="store")
    s.arrow([(550, 695), (610, 695)])
    s.arrow([(850, 695), (910, 695)])

    s.arrow([(270, 330), (300, 330), (300, 165), (330, 165)])
    s.arrow([(155, 300), (155, 92), (1015, 92), (1015, 120)])
    s.arrow([(270, 370), (330, 370)], "offline", at=0.5, ly=-8)
    s.arrow([(270, 410), (300, 410), (300, 695), (330, 695)])
    s.note(40, 778, ["The graph is never built from the generator at run time: it is built from the rows the API "
                     "just read and verified, so entity reads and reasoning always describe the same dataset."])
    return s


# 4. Ontology and domain model -------------------------------------------------
def ontology() -> Svg:
    s = Svg(1400, 800, "MedGraph ontology and domain model",
            "Class hierarchy under BusinessEntity, and the object properties between classes, "
            "including the transitive and inverse properties the reasoner uses.")
    s.heading("Ontology and domain model", "ontology/medgraph.ttl: 15 classes, 16 object properties, 6 datatype properties.")

    s.text(40, 112, "CLASS HIERARCHY (rdfs:subClassOf)", size=10, fill=FAINT, weight=600)
    tree = [
        (0, "BusinessEntity", ""),
        (1, "OrganizationUnit", ""), (2, "Department", ""), (2, "HospitalSite", ""),
        (1, "Person", ""), (2, "FieldServiceEngineer", ""),
        (1, "Equipment", ""), (2, "ProductSystem", "serialNumber"), (2, "Part", "criticality"),
        (1, "KnowledgeResource", "title"), (2, "ServiceProcedure", ""), (2, "KnowledgeArticle", "publishedOn"),
        (1, "Event", ""), (2, "WorkOrder", "status"), (2, "Incident", "severity"),
    ]
    last_at_level: dict[int, float] = {}
    for i, (lvl, name, attr) in enumerate(tree):
        x, y = 40 + lvl * 34, 128 + i * 42
        if lvl:
            px = 40 + (lvl - 1) * 34 + 16
            py = last_at_level[lvl - 1]
            s.raw(f'<path d="M{px},{py} L{px},{y + 16} L{x},{y + 16}" fill="none" stroke="#d4d4d4" stroke-width="1.2"/>')
        s.rect(x, y, 196, 32, rx=8)
        s.text(x + 12, y + 21, name, size=12.5, weight=600 if lvl < 2 else 500)
        if attr:
            s.text(x + 206, y + 21, attr, size=11, fill=FAINT, mono=True)
        last_at_level[lvl] = y + 32

    s.text(520, 112, "OBJECT PROPERTIES (domain to range)", size=10, fill=FAINT, weight=600)
    w, h = 200, 46
    s.box(540, 140, w, h, "Department")
    s.box(830, 140, w, h, "FieldServiceEngineer")
    s.box(1140, 140, w, h, "WorkOrder")
    s.box(1140, 320, w, h, "Incident")
    s.boundary(520, 290, 560, 220, "Equipment")
    s.box(560, 360, w, h, "Part")
    s.box(850, 360, w, h, "ProductSystem")
    s.box(850, 600, w, h, "HospitalSite")
    s.box(1140, 600, w, h, "KnowledgeArticle")
    s.box(560, 600, w, h, "ServiceProcedure")

    s.arrow([(740, 163), (830, 163)], "employs", ly=-14)
    s.arrow([(1140, 163), (1030, 163)], "assignedTo", ly=-14)
    s.arrow([(1240, 186), (1240, 320)], "addresses")
    s.arrow([(1140, 343), (1080, 343)], "affects", ly=-14)
    s.arrow([(760, 383), (850, 383)], "partOf", ly=-14)
    s.arrow([(950, 406), (950, 600)], "installedAt", at=0.62)
    s.arrow([(1140, 623), (1040, 623), (1040, 510)], "documents", at=0.3, ly=-14)
    s.arrow([(660, 600), (660, 510)], "appliesTo")
    s.arrow([(620, 406), (620, 452), (700, 452), (700, 406)], accent=True)
    s.text(588, 476, "dependsOn (transitive)", size=11, fill=TEAL)
    s.arrow([(1340, 612), (1370, 612), (1370, 634), (1340, 634)], accent=True)
    s.text(1170, 672, "supersedes (transitive)", size=11, fill=TEAL)

    s.lines(520, 712, [
        "Inverse pairs used by R2:  partOf / hasPart,  employs / employedBy,  assignedTo / hasAssignee,",
        "installedAt / hostsSystem,  addresses / addressedBy,  affects / affectedBy.",
        "Teal edges are transitive (R1). R3 gives each instance the types of its superclasses.",
    ], size=11.5, fill=MUTED)
    return s


RULE_NAMES = {"R1": "transitivity", "R2": "inverse", "R3": "subclass type"}


# 5. Reasoning and proof flow --------------------------------------------------
def reasoning() -> Svg:
    s = Svg(1400, 880, "MedGraph reasoning and proof flow",
            "Asserted triples pass through rules R1, R2 and R3. Each inferred triple keeps a proof "
            "listing the asserted triples and ontology axioms it came from. Example: PART-0004.")
    s.heading("Reasoning and proof flow", "reasoner.py applies three rules in order. Every inferred triple keeps its proof.")

    s.box(40, 110, 220, 90, "Asserted graph", ["854 triples"], kind="store")
    s.box(310, 110, 200, 90, "R1 transitivity", ["shortest asserted chain"])
    s.box(560, 110, 200, 90, "R2 inverses", ["owl:inverseOf pairs"])
    s.box(810, 110, 200, 90, "R3 subclass types", ["rdfs:subClassOf closure"])
    s.box(1060, 110, 300, 90, "Inferred graph + proofs", ["800 triples: R1 11, R2 281, R3 508"],
          kind="store", accent=True)
    s.arrow([(260, 155), (310, 155)])
    s.arrow([(510, 155), (560, 155)])
    s.arrow([(760, 155), (810, 155)])
    s.arrow([(1010, 155), (1060, 155)], accent=True)
    s.note(40, 230, ["A triple that is already asserted, or already has a proof, is skipped. Proofs cite asserted "
                     "triples only. The asserted graph is not modified."])

    s.text(40, 284, "WORKED EXAMPLE: PART-0004, COLLIMATOR ASSEMBLY (from GET /reason/Part/PART-0004)",
           size=10, fill=FAINT, weight=600)
    cols = (40, 450, 640, 1030)  # premises, rule, inferred, proof

    def premise(x, y, triple, gloss, axiom=False):
        s.rect(x, y, 360, 52 if gloss else 40, fill="#f7f7f7" if axiom else "#ffffff", rx=8)
        s.text(x + 14, y + 22 if gloss else y + 25, triple, size=12, mono=True, fill=MUTED if axiom else "#171717")
        if gloss:
            s.text(x + 14, y + 41, gloss, size=11, fill=FAINT)

    def row(y, rule, premises, inferred, proof, rule_y):
        for i, (t, g, ax) in enumerate(premises):
            premise(cols[0], y + i * 62, t, g, ax)
            py = y + i * 62 + (26 if g else 20)
            s.arrow([(400, py), (425, py), (425, rule_y + 30), (450, rule_y + 30)])
        s.box(cols[1], rule_y, 150, 60, rule, [RULE_NAMES[rule]])
        for j, (t, g) in enumerate(inferred):
            iy = rule_y - 6 + j * 66 - (33 if len(inferred) > 1 else 0)
            s.rect(cols[2], iy, 340, 56, fill="#f0fdfa", stroke=TEAL, rx=8)
            s.text(cols[2] + 14, iy + 23, t, size=12, mono=True, fill=TEAL)
            s.text(cols[2] + 14, iy + 42, g, size=11, fill=MUTED)
            s.arrow([(600, rule_y + 30), (615, rule_y + 30), (615, iy + 28), (640, iy + 28)], accent=True)
            s.arrow([(980, iy + 28), (1030, rule_y + 30)], dash=True)
        s.rect(cols[3], rule_y - 18, 330, 96, fill="#f7f7f7", rx=10)
        s.lines(cols[3] + 16, rule_y + 4, proof, size=11.5, mono=True, fill=MUTED, gap=19)

    row(306, "R1", [
        ("PART-0004 dependsOn PART-0005", "Collimator assembly to Gantry bearing", False),
        ("PART-0005 dependsOn PART-0001", "Gantry bearing to Detector array", False),
        ("dependsOn a owl:TransitiveProperty", None, True),
    ], [("PART-0004 dependsOn PART-0001", "Collimator assembly depends on Detector array")],
        ['"rule": "R1"', '"from": [2 asserted triples]', '"axioms": [1 axiom]', "shown under the inferred fact"],
        rule_y=356)
    row(530, "R2", [
        ("PART-0004 partOf SYS-001", None, False),
        ("partOf owl:inverseOf hasPart", None, True),
    ], [("SYS-001 hasPart PART-0004", "The system lists the part")],
        ['"rule": "R2"', '"from": [1 asserted triple]', '"axioms": [1 axiom]'], rule_y=548)
    row(680, "R3", [
        ("PART-0004 a Part", None, False),
        ("Part subClassOf Equipment", None, True),
        ("Equipment subClassOf BusinessEntity", None, True),
    ], [("PART-0004 a Equipment", "1 axiom in its proof"),
        ("PART-0004 a BusinessEntity", "2 axioms in its proof")],
        ['"rule": "R3"', '"from": [1 asserted triple]', '"axioms": [the subclass path]'], rule_y=720)
    return s


# 6. Agent execution sequence --------------------------------------------------
def agent_sequence() -> Svg:
    s = Svg(1400, 900, "MedGraph agent execution sequence",
            "POST /agent runs the agent loop: the model proposes tool calls, typed read-only tools run "
            "them, the model's final JSON answer plan is checked claim by claim, and only verified claims are rendered.")
    s.heading("Agent execution sequence", "POST /agent, as implemented in api/app.py, agent/agent.py and agent/tools.py.")

    lanes = [("Web app", "agent page", 130), ("API", "POST /agent", 360), ("Agent loop", "agent.answer()", 600),
             ("LLM endpoint", "Ollama", 840), ("Tool registry", "tools.py", 1060), ("Data", "repository or graph", 1270)]
    for name, sub, x in lanes:
        s.rect(x - 90, 100, 180, 52, rx=10)
        s.text(x, 122, name, size=13.5, weight=600, anchor="middle")
        s.text(x, 140, sub, size=11, fill=FAINT, anchor="middle")
        s.raw(f'<line x1="{x}" y1="152" x2="{x}" y2="850" stroke="#d4d4d4" stroke-width="1.2" stroke-dasharray="4 5"/>')
    X = {n: x for n, _, x in lanes}

    def msg(a, b, y, label, ret=False, accent=False):
        s.arrow([(X[a], y), (X[b] - 4 if X[b] > X[a] else X[b] + 4, y)], label, dash=ret, accent=accent, ly=-11)

    msg("Web app", "API", 190, "{question}  1 to 500 chars")
    msg("API", "Agent loop", 230, "answer() in a worker thread, 60 s limit")

    s.rect(470, 258, 910, 470, fill="none", stroke="#a3a3a3", rx=8, dash=True)
    s.text(486, 278, "loop  up to 6 steps", size=11.5, fill=MUTED, weight=600)
    msg("Agent loop", "LLM endpoint", 310, "messages + 5 tool schemas, temperature 0")
    msg("LLM endpoint", "Agent loop", 350, "tool calls, or a final answer", ret=True)

    s.rect(490, 374, 870, 196, fill="none", stroke="#c4c4c4", rx=6, dash=True)
    s.text(504, 393, "alt  [tool calls]", size=11, fill=MUTED, weight=600)
    msg("Agent loop", "Tool registry", 420, "parse arguments (pydantic, extra fields rejected)")
    msg("Tool registry", "Data", 460, "run: SQL read or graph lookup")
    msg("Data", "Tool registry", 495, "rows or facts", ret=True)
    msg("Tool registry", "Agent loop", 535, "result, lists capped at 40; evidence IDs added; recorded in the trace", ret=True)
    s.text(504, 560, "Invalid arguments: an error goes back to the model and nothing runs. A second invalid request "
           "ends the run with \"I don't know.\"", size=10.5, fill=FAINT)

    s.rect(490, 584, 870, 130, fill="none", stroke="#c4c4c4", rx=6, dash=True)
    s.text(504, 603, "alt  [final answer]", size=11, fill=MUTED, weight=600)
    s.rect(620, 618, 720, 84, fill="#f7f7f7", rx=8)
    s.text(636, 642, "Claim verification (code, not the model)", size=12.5, weight=600)
    s.lines(636, 662, [
        "The final message is a JSON answer plan. Each claim is checked against this request's evidence",
        "ledger and the dataset. Only supported claims are rendered, by template. See diagram 09.",
    ], size=11.5)
    s.raw('<line x1="600" y1="618" x2="620" y2="640" stroke="#737373" stroke-width="1.2"/>')

    msg("Agent loop", "API", 770, "AgentResponse {response_status, answer, claims, citations, ...}", ret=True)
    msg("API", "Web app", 812, "200 JSON  (504 on timeout, 503 if the model is unreachable)", ret=True)
    s.note(40, 878, ["Six steps without a plan return \"I don't know.\" A message that is not a plan gets one repair "
                     "request inside the six steps. A tool that raises is recorded as an error, never as evidence."])
    return s


# 7. Deployment: live and static -----------------------------------------------
def deployment() -> Svg:
    s = Svg(1400, 760, "MedGraph deployment: live and static modes",
            "Live mode runs the web app, API and model locally against Snowflake. Static mode builds the "
            "web app on Vercel from committed snapshot JSON, with no API, database or model.")
    s.heading("Deployment", "The data mode is fixed at build time by NEXT_PUBLIC_DATA_MODE. There is no runtime fallback.")

    s.boundary(40, 100, 640, 600, "Live mode", "a developer machine")
    s.box(80, 150, 240, 60, "Browser", [], kind="person")
    s.box(80, 270, 240, 100, "Next.js server", ["next dev or next start, :3000", "DATA_MODE=live (default)"])
    s.box(80, 440, 240, 110, "FastAPI service", ["uvicorn :8000, or Docker", "Compose on 127.0.0.1:8000"])
    s.box(400, 440, 240, 110, "Ollama", ["qwen2.5:7b, :11434", "OLLAMA_CONTEXT_LENGTH", "8192"])
    s.box(400, 600, 240, 80, "backend/.env", ["Snowflake credentials", "git-ignored, server side"],
          kind="store")
    s.box(80, 600, 240, 80, "Snowflake", ["cloud warehouse"], kind="external")
    s.arrow([(160, 210), (160, 270)], "pages", ly=0, lx=28)
    s.arrow([(260, 210), (260, 240), (360, 240), (360, 480), (320, 480)], "JSON from\nthe browser", at=0.5)
    s.arrow([(320, 520), (400, 520)], "chat", ly=-11)
    s.arrow([(430, 600), (430, 575), (290, 575), (290, 550)], "credentials", dash=True, at=0.45)
    s.arrow([(200, 550), (200, 600)], "SQL", lx=22, ly=0)

    s.boundary(720, 100, 640, 600, "Static mode", "Vercel")
    s.box(760, 150, 260, 100, "Snapshot JSON", ["web/public/snapshot", "committed to git"], kind="store")
    s.box(1060, 150, 260, 100, "next build on Vercel", ["VERCEL=1 sets", "DATA_MODE=static"])
    s.box(1060, 320, 260, 90, "Vercel edge", ["static pages + JSON"])
    s.box(1060, 480, 260, 60, "Browser", [], kind="person")
    s.box(760, 320, 260, 230, "Not deployed", [
        "FastAPI service",
        "Snowflake connection",
        "LLM endpoint",
        "",
        "The agent page shows 3",
        "recorded runs, labelled as",
        "recorded, not a live call.",
    ], kind="external")
    s.arrow([(1020, 200), (1060, 200)], "bundled", ly=-11)
    s.arrow([(1190, 250), (1190, 320)], "deploy", lx=30, ly=0)
    s.arrow([(1190, 410), (1190, 480)], "HTTPS", lx=30, ly=0)
    s.note(760, 640, ["The snapshot is regenerated locally with", "python -m medgraph.snapshot and committed."])
    s.note(40, 735, ["A static build reads lib/snapshot.ts instead of the API. Search, entity pages and proofs "
                     "behave the same; only the agent changes."])
    return s


# 8. Trust boundaries ----------------------------------------------------------
def trust_boundaries() -> Svg:
    s = Svg(1340, 720, "MedGraph trust boundaries",
            "Browser input crosses into the local API, which validates it. Secrets stay in backend/.env. "
            "Snowflake access uses a read-only role. Model output is checked before it is returned.")
    s.heading("Trust boundaries", "Where input is validated, where secrets live, and what each part is allowed to do.")

    s.boundary(40, 100, 250, 560, "Browser", "untrusted input")
    s.box(70, 160, 190, 60, "User", [], kind="person")
    s.boundary(330, 100, 680, 560, "Local machine", "the live stack")
    s.box(370, 150, 280, 100, "Web app", ["Renders API data as text;", "no secrets in the bundle"])
    s.boundary(352, 278, 646, 192, "API process", "repository.py holds all SQL")
    s.box(370, 312, 280, 146, "FastAPI service", [
        "CORS: http://localhost:3000",
        "pydantic models, extra fields",
        "rejected, ID pattern checked",
        "limits capped at 500",
    ])
    s.box(700, 312, 280, 146, "Agent", [
        "5 read-only tools, typed args",
        "no write or SQL tool exists",
        "grounding check on output",
        "60 s timeout per request",
    ])
    s.box(370, 500, 280, 110, "backend/.env", ["Snowflake credentials", "git-ignored, read server side"],
          kind="store")
    s.box(700, 500, 280, 110, "Ollama", ["Local model. Its output", "is treated as untrusted."], kind="external")
    s.boundary(1050, 100, 260, 560, "Snowflake", "cloud account")
    s.box(1080, 300, 200, 150, "MEDGRAPH_READER", [
        "USAGE and SELECT only",
        "on CORE and ONTOLOGY",
        "secondary roles off",
        "bound parameters",
    ])
    s.box(1080, 500, 200, 110, "Tables", ["Synthetic data,", "loaded with an", "admin role"], kind="store")

    s.arrow([(260, 190), (370, 200)], "pages")
    s.arrow([(260, 205), (310, 205), (310, 385), (370, 385)], "JSON requests", at=0.6)
    s.arrow([(650, 385), (700, 385)])
    s.arrow([(840, 458), (840, 500)], "prompts", lx=34, ly=0)
    s.arrow([(510, 500), (510, 458)], "env", lx=-22, ly=0, dash=True)
    s.arrow([(998, 360), (1080, 360)], "SELECT", ly=-11)
    s.arrow([(1180, 450), (1180, 500)])
    s.note(40, 696, ["The static demo has none of the right two zones: it serves files only. All data is "
                     "synthetic, so no zone holds personal or patient data."])
    return s


# 9. Claim verification ---------------------------------------------------------
def claim_verification() -> Svg:
    s = Svg(1400, 760, "MedGraph claim verification flow",
            "Tool results become evidence items in a request-scoped ledger. The model's answer plan is a list of "
            "typed claims citing evidence IDs. A deterministic verifier checks each claim against the ledger and "
            "the dataset; supported claims are rendered by template and everything else is withheld.")
    s.heading("Claim verification", "Mission 04: backend/src/medgraph/verification/, called from agent/agent.py.")

    s.box(40, 110, 230, 96, "Tool results", ["six read-only tools", "one call ID each"])
    s.box(330, 110, 290, 96, "Evidence ledger", ["ledger.py: typed items E1, E2 ...", "bound to dataset v1 fingerprint"],
          accent=True)
    s.box(680, 110, 300, 96, "Model (qwen2.5:7b)", ["sees results + evidence IDs", "final message: JSON answer plan"],
          kind="external")
    s.box(1040, 110, 320, 96, "Answer plan", ["plan.py: kind + claims", "not a plan: one repair, within 6 steps"])
    s.arrow([(270, 158), (326, 158)])
    s.arrow([(620, 158), (676, 158)], "IDs + summaries", ly=-14)
    s.arrow([(980, 158), (1036, 158)])

    s.box(40, 270, 520, 150, "Trusted view of dataset v1", [
        "trusted.py: asserted facts, inferred facts with proofs,",
        "ontology (domain, range, subclasses, inverses, transitive),",
        "entity records. Built from the verified readiness state;",
        "fails closed when the source is not verified.",
    ], kind="store")
    s.box(640, 270, 720, 150, "Deterministic verifier", [
        "verifier.py: one rule per claim type (existence, nonexistence, classification, attribute,",
        "relationship, no_relationship, collection, count, quotation, and since Mission 05A",
        "name_not_found, non_membership, no_section).",
        "Checks identity, cited IDs, rule, then the citation. Proofs re-derived. No model, no writes.",
    ], accent=True)
    s.arrow([(1200, 206), (1200, 266)], "claims")
    s.arrow([(475, 206), (475, 240), (760, 240), (760, 266)], "evidence", at=0.6)
    s.arrow([(560, 345), (636, 345)], "agrees?")

    statuses = [("supported", True), ("contradicted", False), ("insufficient_evidence", False),
                ("invalid_reference", False), ("ambiguous", False), ("stale_evidence", False),
                ("unsupported_claim_type", False), ("verification_error", False)]
    x = 40
    for name, ok in statuses:
        w = 140 if len(name) < 16 else 170
        s.rect(x, 470, w, 34, fill="#e6f2f1" if ok else "#f7f7f7", stroke=TEAL if ok else "#c4c4c4", rx=6)
        s.text(x + w / 2, 492, name, size=11.5, anchor="middle", mono=True, fill=TEAL if ok else MUTED)
        x += w + 10
    s.arrow([(1000, 420), (1000, 466)], "one status per claim")

    s.box(40, 560, 600, 120, "Rendered answer", [
        "render.py: template sentence per supported claim,",
        "with its evidence and proof. Response status from the",
        "policy table: answered, partially_answered, not_found, ...",
    ], accent=True)
    s.box(700, 560, 660, 120, "Withheld", [
        "Every other claim: listed with its status and reason,",
        "never shown as fact. Model prose is internal only",
        "(not in the API response).",
    ])
    s.arrow([(125, 504), (125, 556)], accent=True)
    s.arrow([(900, 504), (900, 556)])
    s.note(40, 720, ["Since Mission 05A the plan can also come from a deterministic route (diagram 10), and supported "
                     "claims are checked for structural relevance.",
                     "Not checked: paraphrase, causal, temporal and recommendation claims, and whether the dataset "
                     "itself is right (F-15)."])
    return s


def routing() -> Svg:
    s = Svg(1400, 760, "MedGraph deterministic-first routing",
            "A question is read into a QuestionSpec and its references are resolved against the verified dataset. "
            "A question a fixed route reads is answered by that route without a model call; anything else goes to "
            "the model-assisted loop. Both paths use the same tools, evidence ledger, verifier, relevance check and "
            "renderer.")
    s.heading("Deterministic-first routing", "Mission 05A (ADR 0008): understanding/, agent/router.py, agent/runner.py.")

    s.box(40, 110, 220, 96, "Question", ["user text only", "1 to 500 characters"], kind="person")
    s.box(310, 110, 430, 96, "QuestionSpec and entity resolution", [
        "spec.py, resolve.py: intent, predicate, direction, sections;",
        "references resolved / ambiguous / unresolved / not_found",
    ], accent=True)
    s.box(790, 110, 570, 96, "Knowledge index (verified rows)", [
        "knowledge.py: labels, aliases, part to system, documents;",
        "retrieval.py: BM25 over article and procedure sections",
    ], kind="store")
    s.arrow([(260, 158), (306, 158)])
    s.arrow([(790, 158), (744, 158)], "lookups", ly=-14)

    s.box(40, 270, 640, 160, "Deterministic route (no model call)", [
        "router.py: lookup, classification, relationship and direction,",
        "collection and count, documents (section retrieval), versions,",
        "clarification, not found, name not found, out of scope.",
        "Builds the plan and cites the evidence each claim needs.",
    ], tag="clearly supported questions", accent=True)
    s.box(740, 270, 620, 160, "Model-assisted loop (qwen2.5:7b)", [
        "agent.py: up to 6 model calls, 55 s request deadline;",
        "gets the resolved references, never invents a user reference;",
        "final message is a JSON answer plan.",
        "Used for wording no route reads and for two-hop questions.",
    ], tag="ambiguous or complex questions", kind="external")
    s.arrow([(420, 206), (420, 240), (360, 240), (360, 266)], "a route reads it", at=0.35, accent=True)
    s.arrow([(620, 206), (620, 240), (1050, 240), (1050, 266)], "no route reads it", at=0.6)

    s.box(40, 490, 1320, 80, "Tool runner and evidence ledger", [
        "runner.py: the six read-only tools, identical calls served once per request, call IDs route-N or call-N, "
        "every result registered as typed evidence",
    ])
    s.arrow([(360, 430), (360, 486)])
    s.arrow([(1050, 430), (1050, 486)])

    s.box(40, 620, 420, 96, "Verifier", ["unchanged rules (diagram 09)", "strict citations by default"], accent=True)
    s.box(500, 620, 420, 96, "Relevance and completeness", ["relevance.py: core / supporting / off_question",
                                                            "asked, answered, missing, unavailable"], accent=True)
    s.box(960, 620, 400, 96, "AgentResponse (agent-response/3)", ["answer from supported, on-question claims;",
                                                                  "route, question, relevance, completeness, execution"])
    s.arrow([(250, 570), (250, 616)])
    s.arrow([(460, 668), (496, 668)])
    s.arrow([(920, 668), (956, 668)])
    return s


DIAGRAMS = {
    "01-system-context": system_context,
    "02-containers": containers,
    "03-data-lifecycle": lifecycle,
    "04-ontology-model": ontology,
    "05-reasoning-proof": reasoning,
    "06-agent-sequence": agent_sequence,
    "07-deployment": deployment,
    "08-trust-boundaries": trust_boundaries,
    "09-claim-verification": claim_verification,
    "10-routing": routing,
}

if __name__ == "__main__":
    for name, build in DIAGRAMS.items():
        (OUT / f"{name}.svg").write_text(build().render(), encoding="utf-8")
        print(f"wrote {name}.svg")
