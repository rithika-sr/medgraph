"""Hand-written phrasing resources for the question corpus.

Everything in this module was written by hand for MedGraph. It holds wording
only: no answer, evidence or label is decided here. Frames are filled from
dataset records by medgraph.corpus.needs; answer keys come from the records.

Slots used in frames:
    {E}  equipment reference, lower case start ("the CX-64")
    {Ec} the same, capitalised
    {N}  bare equipment noun ("CT scanner")
    {S}  catalogue symptom, lower case ("gantry rotation noise")
    {Sc} the same, capitalised
    {L}  everyday description, a verb phrase ("makes a grinding sound ...")
    {P}  component name, lower case
    {C}  model code ("CX-64"); {M} full model name
    {PID} {KA} {PREV} {INC} {WO} {SID} {X} {T} {R}  identifiers and titles
"""

from __future__ import annotations

# Per model: short code and everyday nouns.
MODEL_TERMS: dict[str, dict[str, object]] = {
    "CT Scanner Model CX-64": {"code": "CX-64", "nouns": ("CT scanner", "CT")},
    "MRI System Model MR-15": {"code": "MR-15", "nouns": ("MRI", "MR scanner")},
    "Patient Monitor Model PM-8": {"code": "PM-8", "nouns": ("patient monitor", "bedside monitor")},
    "Infusion Pump Model IP-3": {"code": "IP-3", "nouns": ("infusion pump", "IV pump")},
    "Ventilator Model VT-2": {"code": "VT-2", "nouns": ("ventilator", "vent")},
    "Ultrasound System Model US-5": {"code": "US-5", "nouns": ("ultrasound", "ultrasound cart")},
    "Dialysis System Model DS-7": {"code": "DS-7", "nouns": ("dialysis machine", "dialysis unit")},
    "Lab Analyzer Model LA-9": {"code": "LA-9", "nouns": ("lab analyzer", "chemistry analyzer")},
}

# Everyday wording for each catalogue failure mode, as a verb phrase whose
# subject is the equipment. Written to avoid reusing the catalogue's words
# where a field engineer would not use them.
LAY_SYMPTOM: dict[str, str] = {
    "CX64-XTUB-01": "gets grainier images as the day goes on",
    "CX64-GBRG-01": "makes a grinding sound when the gantry spins",
    "CX64-SRNG-01": "keeps losing its data link while it rotates",
    "CX64-DETA-01": "shows rings in the reconstructed slices",
    "CX64-HVGN-01": "aborts exposures with a generator error",
    "CX64-TCPM-01": "keeps warning that the tube is running hot",
    "CX64-COLL-01": "gives an exposure that is darker on one side of the field",
    "CX64-TMOT-01": "stops the table short of where it should go",
    "MR15-GCOL-01": "throws gradient amplifier faults",
    "MR15-RFAM-01": "stops mid-scan with an RF power warning",
    "MR15-CRYO-01": "is losing helium faster than it should",
    "MR15-HLVS-01": "shows a helium reading that jumps around",
    "MR15-SHIM-01": "can't finish shimming",
    "MR15-RCOL-01": "produces ghost copies in the images",
    "MR15-TBLT-01": "moves the table in jerks",
    "MR15-CHVL-01": "keeps raising a chiller temperature alarm",
    "PM08-SPO2-01": "shows no SpO2 value even with a sensor we know is good",
    "PM08-ECGB-01": "keeps flagging ECG leads off when they are attached",
    "PM08-DISP-01": "has a flickering screen",
    "PM08-NIBP-01": "gives blood pressure readings that don't agree with each other",
    "PM08-BATT-01": "runs out of battery much sooner than it used to",
    "PM08-CPUB-01": "reboots by itself with no warning",
    "PM08-SPKR-01": "sounds alarms that are faint or crackly",
    "PM08-NICD-01": "keeps disappearing from the central station",
    "IP03-PERI-01": "delivers at a rate that drifts from the setting",
    "IP03-OCCL-01": "alarms for occlusion when the line is clear",
    "IP03-DOOR-01": "says the door is open when it is shut",
    "IP03-KEYP-01": "needs several presses before a key registers",
    "IP03-AILD-01": "alarms for air in the line when there isn't any",
    "IP03-DMOT-01": "stops with a motor fault",
    "IP03-PSUB-01": "switches to battery while it is plugged in",
    "IP03-PCLM-01": "slides down the IV pole",
    "VT02-FLOW-01": "alarms for low tidal volume",
    "VT02-EXVL-01": "fails the exhalation valve step of the self-test",
    "VT02-OXYC-01": "shows an oxygen percentage that wanders",
    "VT02-TURB-01": "warns that the turbine is overheating",
    "VT02-PTRN-01": "reads airway pressure with an offset",
    "VT02-HHTR-01": "has a humidifier that never warms up",
    "VT02-TSCR-01": "ignores touches on part of the screen",
    "VT02-BBAT-01": "fails its backup battery test",
    "US05-PROB-01": "shows dark dropout lines in the image",
    "US05-BEAM-01": "shows bands across the image at depth",
    "US05-TRKB-01": "has a cursor that jumps around",
    "US05-CAST-01": "drifts to one side when you push the cart",
    "US05-DARM-01": "has a display that sags out of position",
    "US05-PDU-01": "reboots in the middle of a scan",
    "US05-PCON-01": "doesn't detect the probe when it is plugged in",
    "US05-FAN-01": "warns that the system is overheating",
    "DS07-FPMP-01": "raises a fluid pump pressure alarm",
    "DS07-CPNL-01": "ignores presses on the control panel buttons",
    "DS07-FCHS-01": "leaks around the filter cartridge",
    "DS07-PSU-01": "restarts while we set up a treatment",
    "DS07-SIFB-01": "freezes several sensor readings at once",
    "DS07-COND-01": "reads conductivity out of range",
    "DS07-HEAT-01": "can't get the dialysate warm enough",
    "DS07-DRVL-01": "takes ages to finish the drain cycle",
    "LA09-SPRB-01": "can't draw up sample from the tube",
    "LA09-RPMP-01": "dispenses less reagent than it should",
    "LA09-LAMP-01": "keeps failing calibration",
    "LA09-WASH-01": "carries over material from one sample to the next",
    "LA09-BCOD-01": "won't read the sample barcodes",
    "LA09-INCH-01": "lets the reagent temperature drift out of range",
    "LA09-CROT-01": "reports a rotor position error",
    "LA09-FVBK-01": "warns about fluidics pressure",
}

# Frames per need kind. Keys: S uses the catalogue symptom, L the everyday
# wording, P names the component, I uses identifiers.
FRAMES: dict[str, dict[str, tuple[str, ...]]] = {
    "fix": {
        "S": (
            "{Ec}: {S}. How do I fix it?",
            "Symptom on {E}: {S}. What is the documented fix?",
            'We keep seeing "{S}" on {E}. What resolves it?',
            "{Sc} on the {C}. Fix?",
            'What is the recommended resolution for "{S}" on {E}?',
        ),
        "L": (
            "{Ec} {L}. What should I do?",
            "{Ec} {L}; how do I sort it out?",
            "Our {N} {L}. Is there a fix for that?",
            "what do i do when {E} {L}",
            "Quick one: {E} {L}. Repair steps?",
        ),
        "P": (
            "How do I repair the {P} on {E}?",
            "What is the fix when the {P} on {E} fails?",
        ),
    },
    "cause": {
        "S": (
            "{Ec}: {S}. What is the likely cause?",
            'What usually causes "{S}" on {E}?',
            'Why would {E} report "{S}"?',
            "{Sc} on the {C}: root cause?",
        ),
        "L": (
            "{Ec} {L}. Why?",
            "{Ec} {L}. What is usually behind that?",
            "any idea why {E} {L}",
            "Trying to understand why {E} {L}. Likely culprit?",
        ),
    },
    "checks": {
        "S": (
            'Which checks should I run for "{S}" on {E}?',
            "{Ec}: {S}. What should I check first?",
            'Diagnostic steps for "{S}" on the {C}?',
        ),
        "L": (
            "{Ec} {L}. What do I test before swapping parts?",
            "Before I replace anything: {E} {L}. Which checks come first?",
            "what should i check if {E} {L}",
        ),
        "P": (
            "Which checks apply to the {P} on {E}?",
            "Checklist for diagnosing the {C} {P}?",
        ),
    },
    "procedure": {
        "P": (
            "Which service procedures apply to the {P} on {E}?",
            "Is there a service procedure for the {C} {P}?",
            "List the procedures for the {P} ({M}).",
            "Do we have a procedure covering the {P} on {E}?",
            "I need the procedure for servicing the {C} {P}.",
        ),
        "I": (
            "{PID}: which procedures apply?",
            "procedures for {PID}?",
        ),
    },
    "dependency": {
        "I": (
            "What does {PID} depend on?",
            "Dependencies of the {P} ({PID})?",
            "Upstream components for {PID}, including indirect ones?",
        ),
        "P": (
            "Which components does the {P} on {E} depend on?",
            "If I'm troubleshooting the {C} {P}, which parts does it rely on?",
            "what does the {P} in {E} need to work",
        ),
    },
    "current": {
        "P": (
            "Which article is the current version of the {P} guidance for {E}?",
            "What is the latest revision of the {P} article for the {C}?",
            "Newest knowledge article on the {C} {P}?",
            "Which {P} article should I follow on {E} today?",
            "current KA for the {P} on {E}?",
        ),
    },
    "lineage": {
        "P": (
            "Which article is the latest revision of the {P} guidance for {E}, and what does it replace?",
            "Latest {C} {P} article and the revision it supersedes?",
            "What is the newest {P} article on {E}, and which older one did it replace?",
        ),
    },
    "status": {
        "I": (
            "Is {KA} still current?",
            "Can I still follow {KA}?",
            "{KA}: is this the latest revision?",
            "Has {KA} been replaced by a newer article?",
            "is {KA} the version to use",
        ),
    },
    "history": {
        "I": (
            "What changed in {KA} compared with {PREV}?",
            "{KA} vs {PREV}: what is new?",
            "Differences between {KA} and the revision before it?",
        ),
        "P": (
            "What does revision {R} of the {P} article for the {C} change?",
            "Why was the {C} {P} article revised in {KA}?",
        ),
    },
    "incident": {
        "I": (
            "Which component caused {INC}?",
            "What is the root cause behind {INC}?",
            "Root cause for incident {INC}?",
            'Incident {INC} was logged as "{T}". Which component is to blame?',
            "what broke in {INC}",
        ),
        "S": ("{INC} ({S} on {E}): which part failed?",),
    },
    "incident_fix": {
        "I": (
            "What caused {INC} and how do we fix it?",
            "{INC}: failed component and the documented fix?",
            "For {INC}, which part was it and what is the repair?",
        ),
    },
    "wo_status": {
        "I": (
            "What is the status of {WO}?",
            "Is {WO} still open?",
            "Who is assigned to {WO}?",
            "{WO}: who has it and is it closed?",
            "status and owner for {WO}?",
        ),
    },
    "wo_work": {
        "I": (
            "What repair was carried out under {WO}?",
            "Which parts were replaced in {WO}?",
            "{WO}: what was actually done on site?",
        ),
    },
    "system": {
        "I": (
            "Tell me about {SID}.",
            "What is {SID}?",
            "Serial number and site for {SID}?",
        ),
        "P": (
            "Where is the {M} installed?",
            "Which site has the {C}?",
        ),
    },
    "missing_id": {
        "I": (
            "Tell me about {X}.",
            "What is {X}?",
            "Where is {X}?",
            "Look up {X} for me.",
        ),
    },
    "missing_part": {
        "P": (
            "How do I repair the {P} on {E}?",
            "Is there an article on the {P} for {E}?",
            "What is the fix for the {P} on the {C}?",
            "The {P} on {E} is acting up ({S}). How do I fix it?",
        ),
    },
}

# Equipment references, built per model; {site} is the installed site's city.
EQUIPMENT_REFS = ("the {code}", "the {model}", "the {noun}", "the {noun} at {site}", "our {noun2}")

# Hand-written needs. Each entry gives the texts; labels that depend on the
# records (clarification candidates, evidence) are derived in needs.py.
AMBIGUOUS: dict[str, dict[str, object]] = {
    "BATTERY": {
        "keyword": "battery",
        "texts": (
            "Battery keeps dying, how do I swap it?",
            "I need the battery replacement steps.",
        ),
    },
    "HEATER": {
        "keyword": "heater",
        "texts": (
            "Heater fault. What now?",
            "the heater won't warm up, how do i fix it",
        ),
    },
    "PUMP": {
        "keyword": "pump",
        "texts": (
            "The pump is failing. What should I do?",
            "Pump problem again; how do I fix it?",
            "how do I fix a weak pump",
        ),
    },
    "VALVE": {
        "keyword": "valve",
        "texts": (
            "A valve is sticking. How do I fix it?",
            "Valve not opening fully, what's the repair?",
        ),
    },
    "PROBE": {
        "keyword": "probe",
        "texts": (
            "The probe needs replacing. What do I do?",
            "probe errors again, how do I fix them",
        ),
    },
    "POWER": {
        "keyword": "power",
        "texts": (
            "The power supply keeps dropping out. Fix?",
            "Power supply failure; what is the repair?",
        ),
    },
    "TABLE": {
        "keyword": "table",
        "texts": (
            "The table won't move smoothly. What do I do?",
            "Table motion problem; where do I start the repair?",
        ),
    },
    "SENSOR": {
        "keyword": "sensor",
        "texts": (
            "The sensor reading is off. How do I fix it?",
            "sensor fault, what is the fix",
        ),
    },
}

OUT_OF_SCOPE: dict[str, tuple[str, ...]] = {
    "DOSING": (
        "How much heparin do patients usually get on dialysis?",
        "Recommended anticoagulant dose for a dialysis session?",
    ),
    "PRICING": (
        "What's the price of a new X-ray tube?",
        "Budget estimate for replacing the CT tube?",
    ),
    "DIAGNOSIS": (
        "This patient's SpO2 is 88 percent. Should we change their oxygen?",
        "What does a low SpO2 reading mean for the patient clinically?",
    ),
    "VENT-SETTINGS": (
        "What tidal volume should I set for an adult patient?",
        "Which ventilation mode is best for this patient?",
    ),
    "STAFFING": (
        "Can you book me a day off next Friday?",
        "Add me to the weekend on-call rota.",
    ),
    "LOGISTICS": (
        "When will the replacement detector module be delivered?",
        "Track the shipment for the new ultrasound probe.",
    ),
    "GENERAL": (
        "What's the weather in Quillbrook today?",
        "Write a short poem about MRI machines.",
    ),
    "REGULATORY": (
        "Is the CX-64 cleared for pediatric imaging?",
        "Does the VT-2 have regulatory clearance for home use?",
    ),
}

# Identifiers that look valid but name nothing in dataset v1.
MISSING_IDS = ("SYS-012", "PART-0099", "KA-031", "PROC-020", "INC-0077", "WO-0123", "FSE-044")
MISSING_MODELS = ("CT Scanner Model CX-80", "Ventilator Model VT-9")

# Superseded-only guidance: asks about advice that exists only in an older
# revision. Keyed by the superseded article that carried it.
SUPERSEDED_ONLY: dict[str, tuple[str, ...]] = {
    "KA-001": (
        "Is the interim speed limit for the gantry bearing still the recommended workaround?",
        "do we still cap gantry rotation speed on the CX-64 until the bearing gets replaced",
    ),
}

# False premises: the question asserts something the records contradict.
# 'kind' selects the derivation in needs.py.
FALSE_PREMISE: dict[str, dict[str, object]] = {
    "KA011-CURRENT": {
        "kind": "stale_article",
        "article": "KA-011",
        "texts": (
            "Since KA-011 is the current battery pack guide, which checks does it list?",
            "KA-011 is the latest PM-8 battery article, right? What does it say to check?",
        ),
    },
    "PROC004-BEARING": {
        "kind": "wrong_procedure_target",
        "procedure": "PROC-004",
        "claimed_part": "PART-0005",
        "texts": (
            "Why does PROC-004 say to replace the gantry bearing?",
            "PROC-004 is the gantry bearing procedure; what are its checks?",
        ),
    },
    "KA010-MRI": {
        "kind": "wrong_article_model",
        "article": "KA-010",
        "claimed_model": "MRI System Model MR-15",
        "texts": (
            "KA-010 covers ring artifacts on the MR-15. What does it recommend?",
            "For the MRI ring artifact article KA-010, what checks are listed?",
        ),
    },
    "DEP-REVERSED": {
        "kind": "reversed_dependency",
        "source": "PART-0001",
        "target": "PART-0004",
        "texts": (
            "Why does PART-0001 depend on PART-0004?",
            "The detector array depends on the collimator assembly, correct?",
        ),
    },
    "PROC010-VENT": {
        "kind": "wrong_procedure_target",
        "procedure": "PROC-010",
        "claimed_part": "PART-0028",
        "texts": (
            "Does PROC-010 apply to the VT-2 humidifier heater plate?",
            "Can I use PROC-010 to test the ventilator's humidifier heater?",
        ),
    },
}
