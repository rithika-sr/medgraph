"""Deterministic synthetic data for the MedGraph field-service domain.

Everything here is invented: sites, towns, people, models, parts and guidance
text. No real company, product or hospital names. Pure function, no I/O.

    from medgraph.synthetic_data import generate_dataset
    data = generate_dataset(seed=42)   # {"DEPARTMENTS": [...], ...}
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from typing import Any

Row = dict[str, Any]

CRITICALITIES = ("low", "medium", "high", "critical")
SEVERITIES = ("minor", "major", "critical")
STATUSES = ("open", "in_progress", "closed")

ROW_COUNTS = {
    "DEPARTMENTS": 6,
    "HOSPITAL_SITES": 10,
    "FIELD_SERVICE_ENGINEERS": 18,
    "PRODUCT_SYSTEMS": 8,
    "PARTS": 45,
    "SERVICE_PROCEDURES": 12,
    "KNOWLEDGE_ARTICLES": 25,
    "INCIDENTS": 50,
    "WORK_ORDERS": 80,
}
EDGE_COUNTS = {"DEPENDS_ON": 30, "SUPERSEDES": 15, "DOCUMENTS": 40}

ARTICLE_START = date(2024, 12, 1)  # articles span ~2 years from here
ARTICLE_SPAN_DAYS = 730
INCIDENT_START = datetime(2025, 12, 1)  # incidents span ~1 year from here
INCIDENT_SPAN_DAYS = 365
STALE_AFTER_DAYS = 180  # work orders on older incidents are always closed

# --- Invented vocabulary ----------------------------------------------------

DEPARTMENT_NAMES = (
    "Imaging Field Service",
    "Patient Monitoring Service",
    "Surgical Systems Service",
    "Infusion and Respiratory Service",
    "Laboratory Diagnostics Service",
    "Clinical Engineering Support",
)

# (site name, fictional town, region)
SITES = (
    ("Quillbrook Regional Medical Center", "Quillbrook", "North"),
    ("Larkmoor Community Hospital", "Larkmoor", "North"),
    ("Thistlewick General Hospital", "Thistlewick", "East"),
    ("Marrowfield Health Campus", "Marrowfield", "East"),
    ("Vellanport Medical Center", "Vellanport", "South"),
    ("Orrinsgate Teaching Hospital", "Orrinsgate", "South"),
    ("Brindleton Surgical Institute", "Brindleton", "West"),
    ("Saltmere Valley Hospital", "Saltmere", "West"),
    ("Kestrelby Children's Hospital", "Kestrelby", "Central"),
    ("Corvane Heights Medical Center", "Corvane Heights", "Central"),
)

FIRST_NAMES = (
    "Avery", "Jordan", "Priya", "Mateo", "Lena", "Tobias", "Imani", "Kenji",
    "Sofia", "Rowan", "Nadia", "Elias", "Mira", "Dante", "Hana", "Felix",
    "Zara", "Oskar", "Leila", "Theo",
)
LAST_NAMES = (
    "Calloway", "Ferreira", "Nakamura", "Okafor", "Lindqvist", "Moreau",
    "Desai", "Brennan", "Kowalski", "Haddad", "Ventura", "Sorensen",
    "Achebe", "Whitlock", "Marchetti", "Iversen",
)

# One product system per type: (model name, part pool, symptom pool)
SYSTEM_TYPES = (
    ("CT Scanner Model CX-64",
     ("X-ray tube", "Gantry bearing", "Slip ring", "Detector array",
      "High-voltage generator", "Tube cooling pump", "Collimator assembly", "Patient table motor"),
     ("Ring artifacts in reconstructed images", "Tube overheating warning", "Gantry rotation noise")),
    ("MRI System Model MR-15",
     ("Gradient coil", "RF amplifier", "Cryo compressor", "Helium level sensor",
      "Shim power supply", "Receive coil", "Table drive belt", "Chiller valve"),
     ("Helium level dropping", "Image ghosting", "Gradient amplifier fault")),
    ("Patient Monitor Model PM-8",
     ("SpO2 module", "ECG input board", "Display panel", "NIBP pump",
      "Battery pack", "Main CPU board", "Alarm speaker", "Network interface card"),
     ("Intermittent ECG lead-off alarms", "Display flicker", "NIBP readings inconsistent")),
    ("Infusion Pump Model IP-3",
     ("Peristaltic mechanism", "Occlusion sensor", "Door latch assembly", "Keypad membrane",
      "Air-in-line detector", "Drive motor", "Power supply board", "Pole clamp"),
     ("False occlusion alarms", "Air-in-line alarm with no air present", "Flow rate drift")),
    ("Ventilator Model VT-2",
     ("Flow sensor", "Exhalation valve", "Oxygen cell", "Turbine blower",
      "Pressure transducer", "Humidifier heater plate", "Touchscreen controller", "Backup battery"),
     ("Low tidal volume alarm", "Oxygen concentration drift", "Turbine overheating")),
    ("Ultrasound System Model US-5",
     ("Transducer probe", "Beamformer board", "Trackball assembly", "Cart caster",
      "Display arm", "Power distribution unit", "Probe connector", "Cooling fan"),
     ("Dropout lines in image", "Probe not recognized", "System reboots during scan")),
    ("Dialysis System Model DS-7",
     ("Fluid pump module", "Control panel assembly", "Filter cartridge housing", "Power supply unit",
      "Sensor interface board", "Conductivity sensor", "Dialysate heater", "Drain valve"),
     ("Conductivity out of range", "Fluid pump pressure alarm", "Dialysate temperature too low")),
    ("Lab Analyzer Model LA-9",
     ("Sample probe", "Reagent pump", "Photometer lamp", "Wash station",
      "Barcode reader", "Incubator heater", "Cuvette rotor", "Fluidics valve block"),
     ("Calibration failure", "Sample aspiration error", "Reagent temperature out of range")),
)

PROCEDURE_ACTIONS = (
    "Replace", "Calibrate", "Inspect", "Clean and verify", "Test and recertify", "Realign",
)

GUIDANCE_SENTENCES = (
    "Power down the {model} and confirm lockout before opening any service panel.",
    "Inspect the {part} for wear, discoloration or loose connectors.",
    "Check the service log for repeated error codes in the last 30 days.",
    "Replace the {part} if measured values fall outside the published tolerance.",
    "Run the built-in self-test and record the result on the work order.",
    "Verify firmware is at the current approved revision before replacing hardware.",
    "Reseat all cable harnesses connected to the {part} and retest.",
    "Escalate to a senior engineer if the fault reappears within 48 hours.",
    "Perform an electrical safety test after any board-level repair.",
    "Clean filters and vents, since overheating often presents as intermittent faults.",
    "Document serial numbers of any removed component for traceability.",
    "Confirm the fix with the clinical user before closing the work order.",
)

ARTICLE_TOPICS = (
    "Troubleshooting", "Preventive maintenance for", "Known issue with",
    "Field fix for", "Diagnostic checklist for", "Replacement guide for",
)


def _pad(prefix: str, n: int, width: int) -> str:
    return f"{prefix}-{n:0{width}d}"


def _sentences(rng: random.Random, k: int, model: str, part: str) -> str:
    return " ".join(s.format(model=model, part=part) for s in rng.sample(GUIDANCE_SENTENCES, k))


def _forward_edges(
    rng: random.Random,
    candidates: list[tuple[str, str]],
    chain: list[str],
    total: int,
) -> list[tuple[str, str]]:
    """Plant `chain` as consecutive edges, then add unique random candidates.

    Callers only pass candidate pairs that go "forward" in a fixed ordering,
    which guarantees the resulting graph is acyclic.
    """
    edges = [(chain[i], chain[i + 1]) for i in range(len(chain) - 1)]
    seen = set(edges)
    pool = [c for c in candidates if c not in seen]
    rng.shuffle(pool)
    edges.extend(pool[: total - len(edges)])
    return edges


def generate_dataset(seed: int = 42) -> dict[str, list[Row]]:
    """Return every MedGraph table as a list of row dicts, keyed by table name.

    Deterministic for a given seed. Keys are in parent-before-child load order;
    the last key, ENTITY_RELATIONSHIPS, holds DEPENDS_ON, SUPERSEDES and
    DOCUMENTS edges.
    """
    rng = random.Random(seed)

    # Departments, sites, engineers
    departments = [
        {"department_id": _pad("DEPT", i, 3), "name": name}
        for i, name in enumerate(DEPARTMENT_NAMES, 1)
    ]
    sites = [
        {"site_id": _pad("SITE", i, 3), "name": name, "city": city, "region": region}
        for i, (name, city, region) in enumerate(SITES, 1)
    ]
    all_names = [f"{f} {l}" for f in FIRST_NAMES for l in LAST_NAMES]
    engineer_names = rng.sample(all_names, ROW_COUNTS["FIELD_SERVICE_ENGINEERS"])
    engineers = [
        {
            "engineer_id": _pad("FSE", i, 3),
            "name": name,
            "employed_by_department_id": rng.choice(departments)["department_id"],
        }
        for i, name in enumerate(engineer_names, 1)
    ]

    # Product systems: one per type, unique serial numbers
    serials = rng.sample(range(100000, 1000000), ROW_COUNTS["PRODUCT_SYSTEMS"])
    systems = [
        {
            "system_id": _pad("SYS", i, 3),
            "model_name": model,
            "serial_number": f"SN-{serial:06d}",
            "installed_at_site_id": rng.choice(sites)["site_id"],
        }
        for i, ((model, _, _), serial) in enumerate(zip(SYSTEM_TYPES, serials), 1)
    ]

    # Parts: 5 per system plus extras spread over distinct systems
    per_system = [5] * len(systems)
    extra = ROW_COUNTS["PARTS"] - sum(per_system)
    for idx in rng.sample(range(len(systems)), extra):
        per_system[idx] += 1
    parts: list[Row] = []
    for sys_row, (_, pool, _), k in zip(systems, SYSTEM_TYPES, per_system):
        for name in rng.sample(pool, k):
            parts.append({
                "part_id": _pad("PART", len(parts) + 1, 4),
                "name": name,
                "criticality": rng.choices(CRITICALITIES, weights=(3, 4, 2, 1))[0],
                "part_of_system_id": sys_row["system_id"],
            })
    system_by_id = {s["system_id"]: s for s in systems}
    part_by_id = {p["part_id"]: p for p in parts}

    # Service procedures
    procedures = []
    for i in range(1, ROW_COUNTS["SERVICE_PROCEDURES"] + 1):
        part = rng.choice(parts)
        model = system_by_id[part["part_of_system_id"]]["model_name"]
        procedures.append({
            "procedure_id": _pad("PROC", i, 3),
            "title": f"{rng.choice(PROCEDURE_ACTIONS)} {part['name'].lower()} on {model}",
            "body_text": _sentences(rng, 4, model, part["name"].lower()),
        })

    # Knowledge articles: IDs in publication order (KA-001 is oldest)
    offsets = sorted(rng.sample(range(ARTICLE_SPAN_DAYS), ROW_COUNTS["KNOWLEDGE_ARTICLES"]))
    articles = []
    for i, offset in enumerate(offsets, 1):
        part = rng.choice(parts)
        model = system_by_id[part["part_of_system_id"]]["model_name"]
        articles.append({
            "article_id": _pad("KA", i, 3),
            "title": f"{rng.choice(ARTICLE_TOPICS)} {part['name'].lower()} ({model})",
            "body_text": _sentences(rng, 3, model, part["name"].lower()),
            "published_on": ARTICLE_START + timedelta(days=offset),
        })

    # Incidents: IDs in time order, each affects a part or a whole system
    span_seconds = INCIDENT_SPAN_DAYS * 24 * 3600
    times = sorted(rng.sample(range(span_seconds), ROW_COUNTS["INCIDENTS"]))
    incidents = []
    for i, sec in enumerate(times, 1):
        if rng.random() < 0.6:
            part = rng.choice(parts)
            eq_id, eq_class, eq_name = part["part_id"], "Part", part["name"]
            sys_idx = int(part["part_of_system_id"].split("-")[1]) - 1
        else:
            system = rng.choice(systems)
            eq_id, eq_class, eq_name = system["system_id"], "ProductSystem", system["model_name"]
            sys_idx = int(system["system_id"].split("-")[1]) - 1
        symptom = rng.choice(SYSTEM_TYPES[sys_idx][2])
        incidents.append({
            "incident_id": _pad("INC", i, 4),
            "title": f"{symptom}: {eq_name}",
            "severity": rng.choices(SEVERITIES, weights=(5, 3, 1))[0],
            "affects_equipment_id": eq_id,
            "affects_equipment_class": eq_class,
            "created_at": INCIDENT_START + timedelta(seconds=sec),
        })

    # Work orders: one per incident, then extras on random incidents.
    # Created 30 min to 72 h after the incident. IDs assigned in time order.
    # Work orders for incidents older than STALE_AFTER_DAYS (relative to the
    # newest incident) are always closed. The random status draw still happens
    # first so the seeded sequence, and every other value, stays unchanged.
    targets = incidents + rng.choices(incidents, k=ROW_COUNTS["WORK_ORDERS"] - len(incidents))
    period_end = INCIDENT_START + timedelta(days=INCIDENT_SPAN_DAYS)
    stale_cutoff = max(i["created_at"] for i in incidents) - timedelta(days=STALE_AFTER_DAYS)
    drafts = []
    for inc in targets:
        created = inc["created_at"] + timedelta(minutes=rng.randint(30, 72 * 60))
        age_days = (period_end - created).days
        weights = (1, 1, 8) if age_days > 60 else (4, 3, 2)
        status = rng.choices(STATUSES, weights=weights)[0]
        if inc["created_at"] < stale_cutoff:
            status = "closed"
        drafts.append({
            "status": status,
            "assigned_to_engineer_id": rng.choice(engineers)["engineer_id"],
            "addresses_incident_id": inc["incident_id"],
            "created_at": created,
        })
    drafts.sort(key=lambda r: (r["created_at"], r["addresses_incident_id"]))
    work_orders = [{"work_order_id": _pad("WO", i, 4), **d} for i, d in enumerate(drafts, 1)]

    # DEPENDS_ON (Part -> Part): forward edges in a random order, same system only.
    rank = {pid: r for r, pid in enumerate(rng.sample(list(part_by_id), len(parts)))}
    by_system: dict[str, list[str]] = {}
    for p in parts:
        by_system.setdefault(p["part_of_system_id"], []).append(p["part_id"])
    dep_candidates = []
    for members in by_system.values():
        ordered = sorted(members, key=rank.__getitem__)
        dep_candidates += [(a, b) for i, a in enumerate(ordered) for b in ordered[i + 1:]]
    chain_members = sorted(by_system[rng.choice(list(by_system))], key=rank.__getitem__)
    dep_chain = sorted(rng.sample(chain_members, 4), key=rank.__getitem__)
    depends_on = _forward_edges(rng, dep_candidates, dep_chain, EDGE_COUNTS["DEPENDS_ON"])

    # SUPERSEDES (newer article -> older article): IDs are chronological.
    article_ids = [a["article_id"] for a in articles]
    sup_candidates = [
        (article_ids[i], article_ids[j]) for i in range(len(article_ids)) for j in range(i)
    ]
    sup_chain = [article_ids[i] for i in sorted(rng.sample(range(len(article_ids)), 4), reverse=True)]
    supersedes = _forward_edges(rng, sup_candidates, sup_chain, EDGE_COUNTS["SUPERSEDES"])

    # DOCUMENTS (article -> system or part): unique pairs.
    documents: list[tuple[str, str, str]] = []
    seen_docs: set[tuple[str, str]] = set()
    while len(documents) < EDGE_COUNTS["DOCUMENTS"]:
        art = rng.choice(article_ids)
        if rng.random() < 0.4:
            tgt, cls = rng.choice(systems)["system_id"], "ProductSystem"
        else:
            tgt, cls = rng.choice(parts)["part_id"], "Part"
        if (art, tgt) not in seen_docs:
            seen_docs.add((art, tgt))
            documents.append((art, tgt, cls))

    relationships = (
        [{"source_id": a, "source_class": "Part", "relationship_code": "DEPENDS_ON",
          "target_id": b, "target_class": "Part"} for a, b in depends_on]
        + [{"source_id": a, "source_class": "KnowledgeArticle", "relationship_code": "SUPERSEDES",
            "target_id": b, "target_class": "KnowledgeArticle"} for a, b in supersedes]
        + [{"source_id": a, "source_class": "KnowledgeArticle", "relationship_code": "DOCUMENTS",
            "target_id": t, "target_class": c} for a, t, c in documents]
    )

    return {
        "DEPARTMENTS": departments,
        "HOSPITAL_SITES": sites,
        "FIELD_SERVICE_ENGINEERS": engineers,
        "PRODUCT_SYSTEMS": systems,
        "PARTS": parts,
        "SERVICE_PROCEDURES": procedures,
        "KNOWLEDGE_ARTICLES": articles,
        "INCIDENTS": incidents,
        "WORK_ORDERS": work_orders,
        "ENTITY_RELATIONSHIPS": relationships,
    }
