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

from medgraph import scenarios as sc
from medgraph.scenarios import ARTICLE_TOPICS, PROCEDURE_ACTIONS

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
# SUPERSEDES and DOCUMENTS follow the authored article plan in scenarios.py:
# one DOCUMENTS edge per article, one SUPERSEDES edge per later revision.
EDGE_COUNTS = {
    "DEPENDS_ON": 30,
    "SUPERSEDES": sum(len(s.versions) - 1 for s in sc.SCENARIOS),
    "DOCUMENTS": ROW_COUNTS["KNOWLEDGE_ARTICLES"],
    "APPLIES_TO": ROW_COUNTS["SERVICE_PROCEDURES"],
}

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

# Retained only so the seeded random stream keeps its historical draw order:
# the generator still samples from it and discards the result, so that IDs,
# dates, parts, incidents and DEPENDS_ON edges are unchanged from v0. The
# visible text now comes from the scenario catalog.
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


# --- Catalog rules shared by the generator ----------------------------------
# validation.py re-implements these rules from their written description and
# does not import them, so a bug here is caught there.


def scenario_subjects(parts: list[Row], model_of_system: dict[str, str]) -> dict[str, tuple[Row, Any]]:
    """Map each scenario code to (part row, failure mode) for this dataset.

    The authored subject part is used when the system has it. Otherwise the
    substitute is the first part of that system (in PART id order) that is
    not the authored subject of any scenario and not already a substitute; it
    takes its primary failure mode. Substitutes are reported by the manifest.
    """
    by_model: dict[str, list[Row]] = {}
    for p in parts:
        by_model.setdefault(model_of_system[p["part_of_system_id"]], []).append(p)
    authored = {(sc.FAILURE_MODE_BY_CODE[s.failure_mode].model,
                 sc.FAILURE_MODE_BY_CODE[s.failure_mode].part) for s in sc.SCENARIOS}
    taken: set[str] = set()
    out: dict[str, tuple[Row, Any]] = {}
    for scenario in sc.SCENARIOS:
        fm = sc.FAILURE_MODE_BY_CODE[scenario.failure_mode]
        members = by_model[fm.model]
        match = next((p for p in members if p["name"] == fm.part), None)
        if match is None:
            match = next(p for p in members
                         if (fm.model, p["name"]) not in authored and p["part_id"] not in taken)
            fm = sc.failure_modes_for(fm.model, match["name"])[0]
        taken.add(match["part_id"])
        out[scenario.code] = (match, fm)
    return out


def incident_symptom(model: str, part_name: str, drawn_symptom: str) -> str:
    """Symptom of a part incident: the drawn one if it belongs to this part, else the part's own."""
    fm = sc.failure_mode_for_symptom(model, drawn_symptom)
    if fm is not None and fm.part == part_name:
        return drawn_symptom
    return sc.failure_modes_for(model, part_name)[0].symptom


def eligible_engineers(engineers: list[Row], model: str) -> list[Row]:
    """Engineers of the responsible department, else the fallback department, else all."""
    for dept in (sc.RESPONSIBLE_DEPARTMENT[model], sc.FALLBACK_DEPARTMENT):
        pool = [e for e in engineers if e["employed_by_department_id"] == dept]
        if pool:
            return pool
    return list(engineers)


def _procedure_subject(
    part: Row,
    drawn_action: str,
    parts: list[Row],
    model_of_system: dict[str, str],
    used: dict[str, set[str]],
    rng: random.Random,
) -> tuple[Row, str]:
    """Keep the drawn (part, action) when plausible and unused; else the part's
    first unused plausible action; else a random part that still has one."""

    def free(p: Row) -> list[str]:
        fm = sc.failure_modes_for(model_of_system[p["part_of_system_id"]], p["name"])[0]
        return [a for a in fm.actions if a not in used.get(p["part_id"], set())]

    options = free(part)
    if drawn_action in options:
        return part, drawn_action
    if options:
        return part, options[0]
    other = rng.choice([p for p in parts if free(p)])
    return other, free(other)[0]


def generate_dataset(seed: int = 42) -> dict[str, list[Row]]:
    """Return every MedGraph table as a list of row dicts, keyed by table name.

    Deterministic for a given seed. Keys are in parent-before-child load order;
    the last key, ENTITY_RELATIONSHIPS, holds DEPENDS_ON, SUPERSEDES,
    DOCUMENTS and APPLIES_TO edges.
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

    # The seeded stream `rng` keeps its v0 draw order (see GUIDANCE_SENTENCES).
    # Choices that v0 made at random and that must now follow the catalog use
    # a second, independent stream so they cannot shift any v0 draw.
    scenario_rng = random.Random(f"{seed}:scenario")
    model_of_system = {s["system_id"]: s["model_name"] for s in systems}

    # Service procedures: the drawn part and action are kept when the action is
    # plausible for that part's failure mode and not already used on it.
    procedures = []
    proc_targets: list[str] = []
    used_actions: dict[str, set[str]] = {}
    for i in range(1, ROW_COUNTS["SERVICE_PROCEDURES"] + 1):
        part = rng.choice(parts)
        drawn_action = rng.choice(PROCEDURE_ACTIONS)
        _sentences(rng, 4, "", "")  # v0 body draw, discarded
        part, action = _procedure_subject(part, drawn_action, parts, model_of_system,
                                          used_actions, scenario_rng)
        model = model_of_system[part["part_of_system_id"]]
        fm = sc.failure_modes_for(model, part["name"])[0]
        used_actions.setdefault(part["part_id"], set()).add(action)
        procedures.append({
            "procedure_id": _pad("PROC", i, 3),
            "title": f"{action} {sc.lower_name(part['name'])} on {model}",
            "body_text": sc.render_procedure_body(fm, action),
        })
        proc_targets.append(part["part_id"])

    # Knowledge articles: IDs in publication order (KA-001 is oldest). Slot i
    # holds the version named by ARTICLE_PLAN[i]; dates are the v0 dates.
    offsets = sorted(rng.sample(range(ARTICLE_SPAN_DAYS), ROW_COUNTS["KNOWLEDGE_ARTICLES"]))
    subjects = scenario_subjects(parts, model_of_system)
    articles = []
    article_part: list[str] = []
    latest_version: dict[str, str] = {}
    supersedes: list[tuple[str, str]] = []
    for i, (offset, (code, version)) in enumerate(zip(offsets, sc.ARTICLE_PLAN), 1):
        rng.choice(parts), rng.choice(ARTICLE_TOPICS), _sentences(rng, 3, "", "")  # v0 draws
        scenario = sc.SCENARIO_BY_CODE[code]
        part, fm = subjects[code]
        spec = scenario.versions[version - 1]
        article_id = _pad("KA", i, 3)
        articles.append({
            "article_id": article_id,
            "title": sc.article_title(spec.topic, part["name"], fm.model, version),
            "body_text": sc.render_article_body(fm, spec.topic, spec.note),
            "published_on": ARTICLE_START + timedelta(days=offset),
        })
        article_part.append(part["part_id"])
        if code in latest_version:
            supersedes.append((article_id, latest_version[code]))
        latest_version[code] = article_id

    # Incidents: IDs in time order, each affects a part or a whole system.
    # A part incident reports that part's own symptom; a system incident
    # reports one of the system's symptoms without naming a component.
    span_seconds = INCIDENT_SPAN_DAYS * 24 * 3600
    times = sorted(rng.sample(range(span_seconds), ROW_COUNTS["INCIDENTS"]))
    incidents = []
    for i, sec in enumerate(times, 1):
        if rng.random() < 0.6:
            part = rng.choice(parts)
            eq_id, eq_class, eq_name = part["part_id"], "Part", part["name"]
            sys_idx = int(part["part_of_system_id"].split("-")[1]) - 1
        else:
            part = None
            system = rng.choice(systems)
            eq_id, eq_class, eq_name = system["system_id"], "ProductSystem", system["model_name"]
            sys_idx = int(system["system_id"].split("-")[1]) - 1
        symptom = rng.choice(SYSTEM_TYPES[sys_idx][2])
        if part is not None:
            model = model_of_system[part["part_of_system_id"]]
            symptom = incident_symptom(model, part["name"], symptom)
        incidents.append({
            "incident_id": _pad("INC", i, 4),
            "title": f"{symptom}: {eq_name}",
            "severity": rng.choices(SEVERITIES, weights=(5, 3, 1))[0],
            "affects_equipment_id": eq_id,
            "affects_equipment_class": eq_class,
            "created_at": INCIDENT_START + timedelta(seconds=sec),
        })
    incident_model = {
        inc["incident_id"]: (
            model_of_system[part_by_id[inc["affects_equipment_id"]]["part_of_system_id"]]
            if inc["affects_equipment_class"] == "Part"
            else model_of_system[inc["affects_equipment_id"]]
        )
        for inc in incidents
    }

    # Work orders: one per incident, then extras on random incidents.
    # Created 30 min to 72 h after the incident. IDs assigned in time order.
    # Work orders for incidents older than STALE_AFTER_DAYS (relative to the
    # newest incident) are always closed. The random status draw still happens
    # first so the seeded sequence, and every other value, stays unchanged.
    # The engineer comes from the department responsible for the system type.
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
        rng.choice(engineers)  # v0 engineer draw, discarded
        pool = eligible_engineers(engineers, incident_model[inc["incident_id"]])
        drafts.append({
            "status": status,
            "assigned_to_engineer_id": scenario_rng.choice(pool)["engineer_id"],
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

    relationships = (
        [{"source_id": a, "source_class": "Part", "relationship_code": "DEPENDS_ON",
          "target_id": b, "target_class": "Part"} for a, b in depends_on]
        + [{"source_id": a, "source_class": "KnowledgeArticle", "relationship_code": "SUPERSEDES",
            "target_id": b, "target_class": "KnowledgeArticle"} for a, b in supersedes]
        + [{"source_id": a["article_id"], "source_class": "KnowledgeArticle",
            "relationship_code": "DOCUMENTS", "target_id": t, "target_class": "Part"}
           for a, t in zip(articles, article_part)]
        + [{"source_id": p["procedure_id"], "source_class": "ServiceProcedure",
            "relationship_code": "APPLIES_TO", "target_id": t, "target_class": "Part"}
           for p, t in zip(procedures, proc_targets)]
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
