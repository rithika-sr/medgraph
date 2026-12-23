"""Scenario catalog v1: the hand-authored synthetic world behind MedGraph's data.

Everything here is invented for this project and deliberately generic. It is
not maintenance or clinical guidance for any real device: no real brands,
part numbers, standards, tolerances or dosages. Pure data, no I/O, no
randomness.

The generator (synthetic_data.py) consumes this catalog. The validator
(validation.py) checks emitted data against this catalog and against the
separately authored answer key in data/ground_truth/v1/.
"""

from __future__ import annotations

from dataclasses import dataclass

CATALOG_VERSION = "v1"

PROCEDURE_ACTIONS = (
    "Replace", "Calibrate", "Inspect", "Clean and verify", "Test and recertify", "Realign",
)

ARTICLE_TOPICS = (
    "Troubleshooting", "Preventive maintenance for", "Known issue with",
    "Field fix for", "Diagnostic checklist for", "Replacement guide for",
)

# Which body sections each topic renders (see render_article_body).
TOPIC_SECTIONS = {
    "Troubleshooting": ("symptom", "cause", "checks"),
    "Diagnostic checklist for": ("symptom", "cause", "checks"),
    "Known issue with": ("symptom", "cause", "resolution"),
    "Field fix for": ("symptom", "cause", "resolution"),
    "Preventive maintenance for": ("checks", "resolution"),
    "Replacement guide for": ("checks", "resolution"),
}


@dataclass(frozen=True)
class FailureMode:
    """One fictional way a component misbehaves, and its fictional remedy."""

    code: str
    model: str
    part: str
    category: str
    symptom: str
    cause: str
    checks: tuple[str, str]
    actions: tuple[str, ...]  # plausible procedure actions; the first is primary
    resolution: str


@dataclass(frozen=True)
class ArticleVersion:
    topic: str
    note: str = ""  # revision-specific text, rendered only in this version


@dataclass(frozen=True)
class Scenario:
    """An operational scenario: one component, one failure mode, its document lineage."""

    code: str
    failure_mode: str  # FailureMode.code
    versions: tuple[ArticleVersion, ...]  # oldest first; each later version supersedes the previous


def _fm(code, model, part, category, symptom, cause, checks, actions, resolution) -> FailureMode:
    return FailureMode(code, model, part, category, symptom, cause, tuple(checks), tuple(actions), resolution)


CT, MR, PM, IP = ("CT Scanner Model CX-64", "MRI System Model MR-15",
                  "Patient Monitor Model PM-8", "Infusion Pump Model IP-3")
VT, US, DS, LA = ("Ventilator Model VT-2", "Ultrasound System Model US-5",
                  "Dialysis System Model DS-7", "Lab Analyzer Model LA-9")

# Every part in every system's pool has at least one failure mode. The first
# failure mode listed for a part is its primary one.
FAILURE_MODES: tuple[FailureMode, ...] = (
    # --- CT Scanner Model CX-64 ---
    _fm("CX64-XTUB-01", CT, "X-ray tube", "imaging", "Image noise rises late in the day",
        "Tube output weakening with age",
        ("Review the tube usage counter", "Run the image quality phantom scan"),
        ("Inspect", "Replace"), "Replace the tube when the phantom scan stays outside the reference band"),
    _fm("CX64-GBRG-01", CT, "Gantry bearing", "mechanical", "Gantry rotation noise",
        "Bearing race wear causing uneven rotation",
        ("Listen for grinding during a slow rotation test", "Check the rotation log for speed warnings"),
        ("Replace", "Inspect"), "Replace the bearing and repeat the rotation test"),
    _fm("CX64-SRNG-01", CT, "Slip ring", "electrical", "Intermittent data link errors during rotation",
        "Contamination on the slip ring tracks",
        ("Inspect the tracks for dust and wear marks", "Run the data link loop test"),
        ("Clean and verify", "Replace"), "Clean the tracks and brushes, then repeat the loop test"),
    _fm("CX64-DETA-01", CT, "Detector array", "imaging", "Ring artifacts in reconstructed images",
        "A detector channel drifting from its neighbours",
        ("Run the detector calibration scan", "Review the channel gain map"),
        ("Calibrate", "Replace"), "Recalibrate the array, and replace the module if one channel still drifts"),
    _fm("CX64-HVGN-01", CT, "High-voltage generator", "electrical", "Exposure aborted with a generator fault",
        "Arcing in the high-voltage cable connection",
        ("Inspect the cable terminations", "Review the generator fault history"),
        ("Inspect", "Replace"), "Reseat or replace the cable and run a test exposure"),
    _fm("CX64-TCPM-01", CT, "Tube cooling pump", "thermal", "Tube overheating warning",
        "Reduced coolant flow from the tube cooling pump",
        ("Check the coolant flow indicator", "Inspect the pump inlet for blockage"),
        ("Replace", "Inspect", "Clean and verify"), "Clear the inlet or replace the pump, then confirm normal flow"),
    _fm("CX64-COLL-01", CT, "Collimator assembly", "mechanical", "Uneven exposure across the image field",
        "Collimator blades not returning to their home position",
        ("Run the collimator homing self-test", "Inspect the blade drive linkage"),
        ("Calibrate", "Realign", "Inspect"), "Realign the blades and repeat the homing test until it passes"),
    _fm("CX64-TMOT-01", CT, "Patient table motor", "mechanical", "Table stops before reaching its position",
        "Motor drive overload from a binding rail",
        ("Move the table manually and feel for binding", "Review the drive overload log"),
        ("Inspect", "Replace"), "Clear the binding and replace the motor if overloads continue"),
    # --- MRI System Model MR-15 ---
    _fm("MR15-GCOL-01", MR, "Gradient coil", "electrical", "Gradient amplifier fault",
        "An intermittent gradient coil connection",
        ("Inspect the gradient cable connections", "Run the gradient self-test"),
        ("Inspect", "Test and recertify"), "Reseat the connections and repeat the gradient self-test"),
    _fm("MR15-RFAM-01", MR, "RF amplifier", "electrical", "Scans stop with an RF power warning",
        "RF amplifier output falling below its expected level",
        ("Review the RF power log", "Run the amplifier output test"),
        ("Test and recertify", "Replace"), "Replace the amplifier module if the output test fails"),
    _fm("MR15-CRYO-01", MR, "Cryo compressor", "thermal", "Helium level dropping",
        "Cryo compressor running below capacity",
        ("Check the compressor run status", "Inspect the compressor filter"),
        ("Inspect", "Replace", "Clean and verify"), "Service or replace the compressor and monitor the helium level"),
    _fm("MR15-HLVS-01", MR, "Helium level sensor", "sensor", "Helium level reading jumps between values",
        "A noisy helium level sensor",
        ("Compare readings over several hours", "Inspect the sensor wiring"),
        ("Calibrate", "Replace"), "Recalibrate or replace the sensor"),
    _fm("MR15-SHIM-01", MR, "Shim power supply", "electrical", "Shimming fails to converge",
        "Unstable output from the shim power supply",
        ("Review the shim supply status log", "Run the shim supply output test"),
        ("Test and recertify", "Replace"), "Replace the supply if its output test fails"),
    _fm("MR15-RCOL-01", MR, "Receive coil", "imaging", "Image ghosting",
        "A damaged receive coil element",
        ("Run the coil element test", "Inspect the coil cable and plug"),
        ("Test and recertify", "Inspect", "Replace"), "Replace the coil if an element fails the element test"),
    _fm("MR15-TBLT-01", MR, "Table drive belt", "mechanical", "Table movement is jerky",
        "A worn or loose table drive belt",
        ("Inspect the belt for wear", "Check the belt tension"),
        ("Inspect", "Replace", "Realign"), "Adjust the tension or replace the belt"),
    _fm("MR15-CHVL-01", MR, "Chiller valve", "thermal", "Chiller temperature alarm",
        "A chiller valve not opening fully",
        ("Check the valve position indicator", "Inspect the valve actuator"),
        ("Calibrate", "Inspect", "Replace"), "Recalibrate the valve actuator, or replace the valve if it sticks"),
    # --- Patient Monitor Model PM-8 ---
    _fm("PM08-SPO2-01", PM, "SpO2 module", "sensor", "SpO2 reading missing with a known-good sensor",
        "A failed SpO2 module input stage",
        ("Swap in a known-good sensor cable", "Run the module self-test"),
        ("Test and recertify", "Replace"), "Replace the module if the self-test fails"),
    _fm("PM08-ECGB-01", PM, "ECG input board", "electrical", "Intermittent ECG lead-off alarms",
        "A loose connection on the ECG input board",
        ("Run the ECG simulator check", "Inspect the input board connector"),
        ("Inspect", "Test and recertify", "Replace"), "Reseat the connector and replace the board if alarms continue"),
    _fm("PM08-DISP-01", PM, "Display panel", "electrical", "Display flicker",
        "A failing display panel backlight",
        ("Check whether flicker follows brightness changes", "Inspect the display cable"),
        ("Replace", "Inspect"), "Replace the display panel"),
    _fm("PM08-NIBP-01", PM, "NIBP pump", "mechanical", "NIBP readings inconsistent",
        "A weak NIBP pump that inflates slowly",
        ("Run the NIBP leak and inflation test", "Inspect the pump tubing"),
        ("Test and recertify", "Replace"), "Replace the pump if the inflation test fails"),
    _fm("PM08-BATT-01", PM, "Battery pack", "power", "Battery runtime shorter than expected",
        "Battery pack capacity reduced by age",
        ("Run the battery capacity test", "Check the battery cycle count"),
        ("Test and recertify", "Replace"), "Replace the battery pack when the capacity test fails"),
    _fm("PM08-CPUB-01", PM, "Main CPU board", "software", "Monitor restarts without warning",
        "Main CPU board watchdog resets",
        ("Review the restart log", "Confirm the software revision"),
        ("Inspect", "Replace"), "Update the software and replace the board if restarts continue"),
    _fm("PM08-SPKR-01", PM, "Alarm speaker", "electrical", "Alarm tone is quiet or distorted",
        "A damaged alarm speaker",
        ("Run the alarm tone test", "Inspect the speaker grille and wiring"),
        ("Test and recertify", "Replace"), "Replace the speaker and repeat the tone test"),
    _fm("PM08-NICD-01", PM, "Network interface card", "software", "Monitor drops off the central station",
        "Network interface card losing its link",
        ("Check the link indicator", "Inspect the network cable"),
        ("Inspect", "Replace"), "Replace the card if the link keeps dropping"),
    # --- Infusion Pump Model IP-3 (deliberate documentation gap: no articles) ---
    _fm("IP03-PERI-01", IP, "Peristaltic mechanism", "mechanical", "Flow rate drift",
        "Worn rollers in the peristaltic mechanism",
        ("Run the volumetric accuracy test", "Inspect the rollers"),
        ("Test and recertify", "Replace"), "Replace the mechanism if the accuracy test fails"),
    _fm("IP03-OCCL-01", IP, "Occlusion sensor", "sensor", "False occlusion alarms",
        "Occlusion sensor reading high",
        ("Run the occlusion sensor check", "Inspect the sensor face"),
        ("Calibrate", "Replace"), "Recalibrate or replace the sensor"),
    _fm("IP03-DOOR-01", IP, "Door latch assembly", "mechanical", "Door open alarm with the door closed",
        "A worn door latch",
        ("Inspect the latch for wear", "Check the door switch"),
        ("Inspect", "Replace"), "Replace the latch assembly"),
    _fm("IP03-KEYP-01", IP, "Keypad membrane", "electrical", "Keys need repeated presses",
        "A worn keypad membrane",
        ("Run the keypad test", "Inspect the membrane for damage"),
        ("Test and recertify", "Replace"), "Replace the keypad membrane"),
    _fm("IP03-AILD-01", IP, "Air-in-line detector", "sensor", "Air-in-line alarm with no air present",
        "A contaminated air-in-line detector",
        ("Inspect the detector channel", "Run the detector check"),
        ("Clean and verify", "Replace"), "Clean the detector and repeat the check"),
    _fm("IP03-DMOT-01", IP, "Drive motor", "mechanical", "Pump stops with a motor fault",
        "Drive motor stalling under load",
        ("Review the motor fault log", "Run the motor test"),
        ("Test and recertify", "Replace"), "Replace the drive motor"),
    _fm("IP03-PSUB-01", IP, "Power supply board", "power", "Pump switches to battery on mains power",
        "A failing power supply board",
        ("Check the mains indicator", "Inspect the power inlet"),
        ("Inspect", "Replace"), "Replace the power supply board"),
    _fm("IP03-PCLM-01", IP, "Pole clamp", "mechanical", "Pump slips on the pole",
        "A worn pole clamp thread",
        ("Inspect the clamp thread", "Check the clamp grip"),
        ("Inspect", "Replace"), "Replace the pole clamp"),
    # --- Ventilator Model VT-2 ---
    _fm("VT02-FLOW-01", VT, "Flow sensor", "sensor", "Low tidal volume alarm",
        "A contaminated flow sensor reading low",
        ("Run the flow sensor check", "Inspect the sensor for moisture"),
        ("Calibrate", "Replace", "Clean and verify"), "Recalibrate or replace the flow sensor"),
    _fm("VT02-EXVL-01", VT, "Exhalation valve", "mechanical", "Exhalation valve alarm during the self-test",
        "A sticking exhalation valve membrane",
        ("Run the valve self-test", "Inspect the valve membrane"),
        ("Inspect", "Replace", "Clean and verify"), "Replace the valve membrane and repeat the self-test"),
    _fm("VT02-OXYC-01", VT, "Oxygen cell", "sensor", "Oxygen concentration drift",
        "An oxygen cell near the end of its life",
        ("Run the oxygen cell calibration", "Check the cell installation date"),
        ("Calibrate", "Replace"), "Replace the oxygen cell if calibration fails"),
    _fm("VT02-TURB-01", VT, "Turbine blower", "thermal", "Turbine overheating",
        "A blocked turbine air intake",
        ("Inspect the intake filter", "Review the turbine temperature log"),
        ("Clean and verify", "Replace"), "Clean the intake and replace the blower if overheating continues"),
    _fm("VT02-PTRN-01", VT, "Pressure transducer", "sensor", "Airway pressure reading offset",
        "Pressure transducer zero drift",
        ("Run the zero calibration", "Compare against the reference reading"),
        ("Calibrate", "Replace"), "Recalibrate the transducer"),
    _fm("VT02-HHTR-01", VT, "Humidifier heater plate", "thermal", "Humidifier does not reach temperature",
        "A failing heater plate element",
        ("Run the heater plate test", "Inspect the plate connector"),
        ("Test and recertify", "Replace"), "Replace the heater plate"),
    _fm("VT02-TSCR-01", VT, "Touchscreen controller", "electrical", "Touchscreen ignores taps in one area",
        "Touchscreen controller calibration lost",
        ("Run the touchscreen calibration", "Inspect the controller cable"),
        ("Calibrate", "Replace"), "Recalibrate the touchscreen, then replace the controller if needed"),
    _fm("VT02-BBAT-01", VT, "Backup battery", "power", "Backup battery test fails",
        "Backup battery capacity reduced by age",
        ("Run the backup battery test", "Check the battery installation date"),
        ("Test and recertify", "Replace"), "Replace the backup battery"),
    # --- Ultrasound System Model US-5 ---
    _fm("US05-PROB-01", US, "Transducer probe", "imaging", "Dropout lines in image",
        "Failed elements in the transducer probe",
        ("Run the probe element test", "Inspect the probe lens for damage"),
        ("Test and recertify", "Replace"), "Replace the probe if the element test fails"),
    _fm("US05-BEAM-01", US, "Beamformer board", "imaging", "Image shows banding at depth",
        "A beamformer board channel fault",
        ("Run the beamformer diagnostics", "Inspect the board seating"),
        ("Inspect", "Replace"), "Reseat or replace the beamformer board"),
    _fm("US05-TRKB-01", US, "Trackball assembly", "mechanical", "Cursor moves erratically",
        "A dirty trackball assembly",
        ("Inspect the trackball rollers", "Run the input device test"),
        ("Clean and verify", "Replace"), "Clean the trackball and repeat the input test"),
    _fm("US05-CAST-01", US, "Cart caster", "mechanical", "Cart pulls to one side",
        "A worn cart caster",
        ("Inspect the caster wheels", "Check the caster brake"),
        ("Inspect", "Replace"), "Replace the worn caster"),
    _fm("US05-DARM-01", US, "Display arm", "mechanical", "Display droops from its position",
        "A loose display arm joint",
        ("Inspect the arm joint", "Check the arm tension"),
        ("Inspect", "Realign", "Replace"), "Adjust the joint tension"),
    _fm("US05-PDU-01", US, "Power distribution unit", "power", "System reboots during scan",
        "Power distribution unit dropping its output",
        ("Review the power event log", "Inspect the unit connections"),
        ("Inspect", "Replace"), "Replace the power distribution unit"),
    _fm("US05-PCON-01", US, "Probe connector", "electrical", "Probe not recognized",
        "Bent pins in the probe connector",
        ("Inspect the connector pins", "Try a known-good probe"),
        ("Inspect", "Replace", "Clean and verify"), "Replace the connector if pins are damaged"),
    _fm("US05-FAN-01", US, "Cooling fan", "thermal", "System overheating warning",
        "A cooling fan running slowly",
        ("Check the fan speed status", "Inspect the fan for dust"),
        ("Clean and verify", "Replace"), "Clean or replace the fan"),
    # --- Dialysis System Model DS-7 ---
    _fm("DS07-FPMP-01", DS, "Fluid pump module", "fluidic", "Fluid pump pressure alarm",
        "A partially blocked fluid pump module",
        ("Run the pump pressure test", "Inspect the pump inlet"),
        ("Clean and verify", "Replace"), "Clear the blockage or replace the pump module"),
    _fm("DS07-CPNL-01", DS, "Control panel assembly", "electrical", "Control panel buttons unresponsive",
        "A failing control panel assembly",
        ("Run the panel input test", "Inspect the panel cable"),
        ("Inspect", "Replace"), "Replace the control panel assembly"),
    _fm("DS07-FCHS-01", DS, "Filter cartridge housing", "fluidic", "Leak at the filter cartridge",
        "A cracked filter cartridge housing seal",
        ("Inspect the housing seal", "Run the leak test"),
        ("Inspect", "Replace"), "Replace the housing seal and repeat the leak test"),
    _fm("DS07-PSU-01", DS, "Power supply unit", "power", "System restarts during treatment setup",
        "Power supply unit output dropping",
        ("Review the power event log", "Inspect the supply connections"),
        ("Inspect", "Replace"), "Replace the power supply unit"),
    _fm("DS07-SIFB-01", DS, "Sensor interface board", "electrical", "Several sensor readings freeze together",
        "A sensor interface board communication fault",
        ("Review the sensor communication log", "Inspect the board connectors"),
        ("Inspect", "Replace"), "Reseat the connectors and replace the board if the fault returns"),
    _fm("DS07-COND-01", DS, "Conductivity sensor", "sensor", "Conductivity out of range",
        "Deposits on the conductivity sensor",
        ("Run the conductivity calibration", "Inspect the sensor for deposits"),
        ("Calibrate", "Clean and verify", "Replace"), "Clean and recalibrate the sensor"),
    _fm("DS07-HEAT-01", DS, "Dialysate heater", "thermal", "Dialysate temperature too low",
        "A failing dialysate heater element",
        ("Run the heater test", "Check the temperature sensor reading"),
        ("Test and recertify", "Replace"), "Replace the heater if the heater test fails"),
    _fm("DS07-DRVL-01", DS, "Drain valve", "fluidic", "Drain cycle takes longer than usual",
        "A drain valve not opening fully",
        ("Run the drain valve test", "Inspect the valve for debris"),
        ("Inspect", "Clean and verify", "Replace"), "Clean the valve or replace it if it sticks"),
    # --- Lab Analyzer Model LA-9 ---
    _fm("LA09-SPRB-01", LA, "Sample probe", "fluidic", "Sample aspiration error",
        "A partially blocked sample probe",
        ("Inspect the probe tip", "Run the aspiration check"),
        ("Clean and verify", "Replace"), "Clean the probe and replace it if aspiration errors continue"),
    _fm("LA09-RPMP-01", LA, "Reagent pump", "fluidic", "Reagent volume low on dispense",
        "Air in the reagent pump line",
        ("Run the reagent prime cycle", "Inspect the pump line for bubbles"),
        ("Clean and verify", "Replace"), "Prime the line and replace the pump if volumes stay low"),
    _fm("LA09-LAMP-01", LA, "Photometer lamp", "imaging", "Calibration failure",
        "Photometer lamp output reduced by age",
        ("Review the lamp hours", "Run the photometer check"),
        ("Replace", "Test and recertify"), "Replace the lamp and recalibrate"),
    _fm("LA09-WASH-01", LA, "Wash station", "fluidic", "Carryover between samples",
        "A blocked wash station nozzle",
        ("Inspect the wash nozzles", "Run the wash check"),
        ("Clean and verify", "Inspect"), "Clean the nozzles and repeat the wash check"),
    _fm("LA09-BCOD-01", LA, "Barcode reader", "sensor", "Sample barcodes not read",
        "A dirty barcode reader window",
        ("Clean the reader window", "Run the read test"),
        ("Clean and verify", "Replace"), "Clean or replace the reader"),
    _fm("LA09-INCH-01", LA, "Incubator heater", "thermal", "Reagent temperature out of range",
        "An incubator heater that cycles unevenly",
        ("Review the incubator temperature log", "Run the heater test"),
        ("Test and recertify", "Replace"), "Replace the heater if the temperature stays out of range"),
    _fm("LA09-CROT-01", LA, "Cuvette rotor", "mechanical", "Rotor position error",
        "Cuvette rotor drifting from its index position",
        ("Run the rotor index test", "Inspect the rotor drive"),
        ("Realign", "Test and recertify", "Inspect"), "Realign the rotor and repeat the index test"),
    _fm("LA09-FVBK-01", LA, "Fluidics valve block", "fluidic", "Fluidics pressure warning",
        "A sticking valve in the fluidics block",
        ("Run the valve cycle test", "Inspect the block for leaks"),
        ("Inspect", "Clean and verify", "Replace"), "Clean or replace the valve block"),
)

FAILURE_MODE_BY_CODE = {fm.code: fm for fm in FAILURE_MODES}

# Department responsible for each system type. DEPT-003 (Surgical Systems
# Service) has no system type in this dataset and therefore no work orders.
RESPONSIBLE_DEPARTMENT = {
    CT: "DEPT-001", MR: "DEPT-001", US: "DEPT-001",
    PM: "DEPT-002",
    IP: "DEPT-004", VT: "DEPT-004",
    LA: "DEPT-005",
    DS: "DEPT-006",
}
FALLBACK_DEPARTMENT = "DEPT-006"

# System types deliberately left without any knowledge article.
GAP_SYSTEM_MODELS = (IP,)

_v = ArticleVersion
SCENARIOS: tuple[Scenario, ...] = (
    Scenario("SC-01", "CX64-GBRG-01", (
        _v("Field fix for", "Interim workaround: limit gantry rotation speed until the bearing is replaced."),
        _v("Field fix for", "Revision 2 adds a rotation log review before the bearing is replaced."),
        _v("Field fix for", "Revision 3 removes the interim speed limit; replace the bearing instead."),
        _v("Field fix for", "Revision 4 is the current version."),
    )),
    Scenario("SC-02", "CX64-DETA-01", (_v("Troubleshooting"),)),
    Scenario("SC-03", "CX64-COLL-01", (_v("Known issue with"),)),
    Scenario("SC-04", "CX64-TCPM-01", (
        _v("Diagnostic checklist for"),
        _v("Diagnostic checklist for", "Revision 2 adds the pump inlet inspection."),
    )),
    Scenario("SC-05", "MR15-CRYO-01", (_v("Known issue with"),)),
    Scenario("SC-06", "MR15-RCOL-01", (
        _v("Troubleshooting"),
        _v("Troubleshooting", "Revision 2 adds the cable and plug inspection."),
    )),
    Scenario("SC-07", "MR15-CHVL-01", (_v("Preventive maintenance for"),)),
    Scenario("SC-08", "PM08-ECGB-01", (_v("Troubleshooting"),)),
    Scenario("SC-09", "PM08-DISP-01", (_v("Known issue with"),)),
    Scenario("SC-10", "PM08-BATT-01", (
        _v("Replacement guide for"),
        _v("Replacement guide for", "Revision 2 adds the cycle count check."),
    )),
    Scenario("SC-11", "VT02-OXYC-01", (
        _v("Field fix for"),
        _v("Field fix for", "Revision 2 checks the installation date before calibrating."),
    )),
    Scenario("SC-12", "US05-PROB-01", (_v("Troubleshooting"),)),
    Scenario("SC-13", "US05-PCON-01", (_v("Field fix for"),)),
    Scenario("SC-14", "DS07-COND-01", (_v("Diagnostic checklist for"),)),
    Scenario("SC-15", "DS07-HEAT-01", (_v("Known issue with"),)),
    Scenario("SC-16", "LA09-SPRB-01", (_v("Troubleshooting"),)),
    Scenario("SC-17", "LA09-RPMP-01", (_v("Field fix for"),)),
    Scenario("SC-18", "LA09-LAMP-01", (_v("Diagnostic checklist for"),)),
)
SCENARIO_BY_CODE = {s.code: s for s in SCENARIOS}

# Article slots in publication order: KA-001 is the oldest. Each entry is
# (scenario code, version number). Versions of one scenario appear in order.
ARTICLE_PLAN: tuple[tuple[str, int], ...] = (
    ("SC-01", 1), ("SC-08", 1), ("SC-04", 1), ("SC-06", 1), ("SC-12", 1),
    ("SC-11", 1), ("SC-14", 1), ("SC-01", 2), ("SC-16", 1), ("SC-02", 1),
    ("SC-10", 1), ("SC-05", 1), ("SC-17", 1), ("SC-01", 3), ("SC-13", 1),
    ("SC-04", 2), ("SC-09", 1), ("SC-07", 1), ("SC-06", 2), ("SC-15", 1),
    ("SC-11", 2), ("SC-03", 1), ("SC-10", 2), ("SC-18", 1), ("SC-01", 4),
)

SECTION_LABELS = {
    "symptom": "Symptom",
    "cause": "Likely cause",
    "checks": "Checks",
    "resolution": "Resolution",
}


def lower_name(name: str) -> str:
    """Lowercase a part name for running text, keeping acronyms (ECG, NIBP, SpO2)."""
    return " ".join(w if w[1:] != w[1:].lower() else w.lower() for w in name.split())


def failure_modes_for(model: str, part: str) -> list[FailureMode]:
    """Failure modes of one part, primary first."""
    return [fm for fm in FAILURE_MODES if fm.model == model and fm.part == part]


def failure_mode_for_symptom(model: str, symptom: str) -> FailureMode | None:
    """The failure mode whose symptom is ``symptom`` on ``model``, if any."""
    hits = [fm for fm in FAILURE_MODES if fm.model == model and fm.symptom == symptom]
    return hits[0] if hits else None


def _section(fm: FailureMode, name: str) -> str:
    value = {"symptom": fm.symptom, "cause": fm.cause, "resolution": fm.resolution,
             "checks": "; ".join(fm.checks)}[name]
    return f"{SECTION_LABELS[name]}: {value}."


def render_article_body(fm: FailureMode, topic: str, note: str = "") -> str:
    """Article body: an applicability line, the topic's sections, and a revision note."""
    lines = [f"Applies to: {lower_name(fm.part)} on {fm.model}."]
    lines += [_section(fm, s) for s in TOPIC_SECTIONS[topic]]
    if note:
        lines.append(f"Revision note: {note}")
    return " ".join(lines)


def render_procedure_body(fm: FailureMode, action: str) -> str:
    """Procedure body: purpose, checks, the action, and recording the result."""
    return " ".join([
        f"Applies to: {lower_name(fm.part)} on {fm.model}.",
        f"Purpose: {action.lower()} the {lower_name(fm.part)} when the symptom is: {lower_name(fm.symptom)}.",
        _section(fm, "checks"),
        _section(fm, "resolution"),
        "Record: note the result on the work order.",
    ])


def article_title(topic: str, part: str, model: str, version: int) -> str:
    title = f"{topic} {lower_name(part)} ({model})"
    return title if version == 1 else f"{title}, revision {version}"
