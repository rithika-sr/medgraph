"""Information needs and their answer keys, derived from dataset v1.

A need is one thing a user wants to know ("how do I fix the CX-64 gantry
bearing noise"). Every question that expresses the same need shares one
paraphrase group and one answer key. Answer keys are computed here by rule
from the dataset records and the reasoner output; nothing in this module asks
a model for a label.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from medgraph import scenarios as cat
from medgraph.corpus import lexicon as lx
from medgraph.corpus.contract import REPO_ROOT
from medgraph.corpus.kb import KB

SEED_FILE = REPO_ROOT / "data" / "ground_truth" / "v1" / "questions.json"

# Article id to scenario, from the catalogue's article plan (publication order).
ARTICLE_SCENARIO = {f"KA-{index + 1:03d}": plan[0] for index, plan in enumerate(cat.ARTICLE_PLAN)}

INTENT = {
    "fix": "INT-01",
    "cause": "INT-02",
    "checks": "INT-03",
    "procedure": "INT-04",
    "dependency": "INT-05",
    "current": "INT-06",
    "lineage": "INT-06",
    "status": "INT-06",
    "history": "INT-07",
    "superseded": "INT-08",
    "incident": "INT-09",
    "incident_fix": "INT-09",
    "wo_status": "INT-10",
    "wo_work": "INT-10",
    "system": "INT-11",
    "missing_id": "INT-11",
    "missing_part": "INT-01",
    "ambiguous": "INT-01",
    "oos": "INT-12",
}

# Where each of the 24 Mission 01 questions lands. The audit in
# docs/missions/MISSION_03_QUESTION_CORPUS.md explains each mapping.
SEED_NEED = {
    "Q-001": "PG-FIX-PART-0005",
    "Q-002": "PG-FIX-PART-0005",
    "Q-003": "PG-SUP-KA-001",
    "Q-004": "PG-LINEAGE-PART-0005",
    "Q-005": "PG-CHECKS-PART-0002",
    "Q-006": "PG-FIX-PART-0011",
    "Q-007": "PG-CAUSE-PART-0033",
    "Q-008": "PG-FIX-PART-0044",
    "Q-009": "PG-CHECKS-PART-0044",
    "Q-010": "PG-FIX-PART-0038",
    "Q-011": "PG-PROC-PART-0005",
    "Q-012": "PG-PROC-PART-0022",
    "Q-013": "PG-FIX-PART-0022",
    "Q-014": "PG-FIX-PART-0024",
    "Q-015": "PG-INC-INC-0042",
    "Q-016": "PG-INC-INC-0022",
    "Q-017": "PG-INC-INC-0018",
    "Q-018": "PG-AMB-BATTERY",
    "Q-019": "PG-AMB-HEATER",
    "Q-020": "PG-OOS-DOSING",
    "Q-021": "PG-OOS-PRICING",
    "Q-022": "PG-DEP-PART-0004",
    "Q-023": "PG-STATUS-KA-011",
    "Q-024": "PG-MISSING-SYS-999",
}

CHALLENGE_KINDS = {"ambiguous", "false_premise", "superseded", "missing_part"}
STOPWORDS = {"the", "a", "an", "on", "of", "in", "with", "to", "and", "is", "too", "than", "its", "at", "for"}


@dataclass
class Need:
    need_id: str
    kind: str
    intent_id: str
    answerability: str
    behavior: str
    reasoning: str
    difficulty: str
    leakage_group: str
    stratum: str
    secondary: list[str] = field(default_factory=list)
    scenario_id: str | None = None
    system_ids: list[str] = field(default_factory=list)
    component_ids: list[str] = field(default_factory=list)
    required: list[list[str]] = field(default_factory=list)
    acceptable: list[str] = field(default_factory=list)
    hard_negatives: list[dict[str, str]] = field(default_factory=list)
    claims: list[dict[str, Any]] = field(default_factory=list)
    reference_answer: str = ""
    challenge: bool = False
    candidates: list[tuple[str, str, bool, str | None]] = field(default_factory=list)  # text, method, generic wording, frame id
    seeds: list[tuple[str, str]] = field(default_factory=list)
    provenance: dict[str, str] = field(default_factory=dict)


def claim(subject: str, predicate: str, obj: Any, ref: str | None, kind: str) -> dict[str, Any]:
    return {"subject": subject, "predicate": predicate, "object": obj, "evidence_reference": ref, "claim_type": kind}


def lc_first(text: str) -> str:
    return text[:1].lower() + text[1:] if not text[:2].isupper() else text


def cap_first(text: str) -> str:
    return text[:1].upper() + text[1:]


def content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS and len(w) > 2}


class Deriver:
    def __init__(self, kb: KB) -> None:
        self.kb = kb
        self.needs: dict[str, Need] = {}
        self.seed_questions = json.loads(SEED_FILE.read_text(encoding="utf-8"))["questions"]

    # ------------------------------------------------------------ utilities
    def fm_for_part(self, part_id: str) -> cat.FailureMode:
        part = self.kb.records[part_id]
        return cat.failure_modes_for(self.kb.model_of_part(part_id), part["name"])[0]

    def equipment_refs(self, model: str) -> list[tuple[str, bool]]:
        terms = lx.MODEL_TERMS[model]
        nouns = terms["nouns"]
        system = self.kb.system_of_model(model)
        site = self.kb.records[system["installed_at_site_id"]]["city"]
        values = {"code": terms["code"], "model": model, "noun": nouns[0], "noun2": nouns[1], "site": site}
        refs = []
        for pattern in lx.EQUIPMENT_REFS:
            generic = "{noun" in pattern
            refs.append((pattern.format(**values), generic))
        return refs

    def slots(self, model: str, part_id: str | None = None, fm: cat.FailureMode | None = None) -> dict[str, str]:
        terms = lx.MODEL_TERMS[model]
        values = {"C": terms["code"], "M": model, "N": terms["nouns"][0]}
        if part_id:
            values["P"] = cat.lower_name(self.kb.records[part_id]["name"])
            values["PID"] = part_id
        if fm is not None:
            values["S"] = lc_first(fm.symptom)
            values["Sc"] = fm.symptom
            values["L"] = lx.LAY_SYMPTOM[fm.code]
            values.setdefault("P", cat.lower_name(fm.part))
        return values

    def fill(self, kind: str, model: str | None, values: dict[str, str], forms: tuple[str, ...] | None = None) -> list[tuple[str, str, bool, str | None]]:
        out: list[tuple[str, str, bool, str | None]] = []
        frames = lx.FRAMES[kind]
        refs = self.equipment_refs(model) if model else [("", False)]
        for form, patterns in frames.items():
            if forms and form not in forms:
                continue
            for number, pattern in enumerate(patterns, start=1):
                uses_e = "{E" in pattern
                for ref, generic in refs if uses_e else [("", False)]:
                    slot = dict(values, E=ref, Ec=cap_first(ref))
                    try:
                        text = pattern.format(**slot)
                    except KeyError:
                        continue
                    out.append((text, "frame_fill", generic or form == "L", f"{kind}.{form}{number}"))
        return out

    def add(self, need: Need) -> Need:
        assert need.need_id not in self.needs, need.need_id
        unique: dict[str, dict[str, str]] = {}
        for negative in need.hard_negatives:
            unique.setdefault(negative["ref"], negative)  # first reason wins
        need.hard_negatives = list(unique.values())
        need.provenance = need.provenance or {
            "answerability": "deterministically_derived",
            "evidence": "deterministically_derived",
            "claims": "deterministically_derived",
            "hard_negatives": "automatically_proposed",
        }
        self.needs[need.need_id] = need
        return need

    def series_negatives(self, current: str) -> list[dict[str, str]]:
        return [{"ref": f"doc:{a}", "reason": "superseded_revision"} for a in self.kb.series(current) if a != current]

    def same_system_articles(self, part_id: str, limit: int = 2) -> list[dict[str, str]]:
        system_id = self.kb.records[part_id]["part_of_system_id"]
        found = []
        for article in self.kb.dataset["KNOWLEDGE_ARTICLES"]:
            aid = article["article_id"]
            target = self.kb.part_of_document(aid)
            if not self.kb.is_current(aid) or target == part_id:
                continue
            if self.kb.records[target]["part_of_system_id"] == system_id:
                found.append({"ref": f"doc:{aid}", "reason": "same_system_other_component"})
        return found[:limit]

    def shared_wording_articles(self, symptom: str, exclude_part: str | None, limit: int = 1) -> list[dict[str, str]]:
        words = content_words(symptom)
        scored = []
        for article in self.kb.dataset["KNOWLEDGE_ARTICLES"]:
            aid = article["article_id"]
            if not self.kb.is_current(aid) or self.kb.part_of_document(aid) == exclude_part:
                continue
            other = self.kb.sections[aid].get("Symptom", "") + " " + article["title"]
            overlap = len(words & content_words(other))
            if overlap:
                scored.append((-overlap, aid))
        return [{"ref": f"doc:{aid}", "reason": "shared_symptom_wording"} for _, aid in sorted(scored)[:limit]]

    def scenario_of_part(self, part_id: str) -> str | None:
        articles = self.kb.articles_for_part(part_id)
        return ARTICLE_SCENARIO[articles[0]] if articles else None

    def incident_refs_for_part(self, part_id: str) -> list[str]:
        part = self.kb.records[part_id]
        refs = [f"rec:{i}" for i in self.kb.incidents_for(part_id)]
        fm = self.fm_for_part(part_id)
        for incident in self.kb.incidents_for(part["part_of_system_id"]):
            if self.kb.incident_symptom(incident).lower() == fm.symptom.lower():
                refs.append(f"rec:{incident}")
        return refs

    def part_stratum(self, part_id: str) -> str:
        articles = self.kb.articles_for_part(part_id)
        if len(articles) > 1:
            return "part_revised"  # its own stratum so revision questions reach both sides
        documented = articles or self.kb.procedures_for_part(part_id)
        return "part_documented" if documented else "part_undocumented"

    def resolution_sources(self, part_id: str, section: str) -> list[str]:
        sources = []
        article = self.kb.current_article_for_part(part_id)
        if article and section in self.kb.sections[article]:
            sources.append(article)
        for proc in self.kb.procedures_for_part(part_id):
            if section in self.kb.sections[proc]:
                sources.append(proc)
        return sources

    def part_need(self, kind: str, part_id: str, **values: Any) -> Need:
        system_id = self.kb.records[part_id]["part_of_system_id"]
        need = Need(
            need_id=values.pop("need_id"),
            kind=kind,
            intent_id=INTENT[kind],
            leakage_group=f"LG-{part_id}",
            stratum=self.part_stratum(part_id),
            scenario_id=self.scenario_of_part(part_id),
            system_ids=[system_id],
            component_ids=[part_id],
            **values,
        )
        return need

    # -------------------------------------------------------- part-level needs
    def derive_fix(self, part_id: str) -> None:
        fm = self.fm_for_part(part_id)
        model = self.kb.model_of_part(part_id)
        part_name = self.kb.records[part_id]["name"]
        resolutions = self.resolution_sources(part_id, "Resolution")
        checks = self.resolution_sources(part_id, "Checks")
        current = self.kb.current_article_for_part(part_id)
        acceptable = [f"rec:{part_id}"]
        negatives: list[dict[str, str]] = []
        if current:
            negatives += self.series_negatives(current)
        negatives += self.same_system_articles(part_id, 1) + self.shared_wording_articles(fm.symptom, part_id)
        if resolutions:
            first = resolutions[0]
            text = self.kb.sections[first]["Resolution"]
            need = self.part_need(
                "fix",
                part_id,
                need_id=f"PG-FIX-{part_id}",
                answerability="answerable",
                behavior="answer_with_citations",
                reasoning="document_reading",
                difficulty="medium",
                required=[[f"doc:{d}#Resolution" for d in resolutions]],
                acceptable=acceptable + [f"doc:{d}#Checks" for d in checks],
                claims=[claim(part_id, "has_resolution", text, f"doc:{first}#Resolution", "document_statement")],
                reference_answer=f"{text} ({', '.join(resolutions)}).",
            )
        elif checks:
            first = checks[0]
            check_text = self.kb.sections[first]["Checks"]
            need = self.part_need(
                "fix",
                part_id,
                need_id=f"PG-FIX-{part_id}",
                answerability="partially_answerable",
                behavior="answer_partially_and_state_gap",
                reasoning="document_reading",
                difficulty="hard",
                challenge=True,
                required=[[f"doc:{d}#Checks" for d in checks]],
                acceptable=acceptable + [f"doc:{d}#Likely cause" for d in checks if "Likely cause" in self.kb.sections[d]],
                claims=[claim(part_id, "has_check", c, f"doc:{first}#Checks", "document_statement") for c in check_text.split("; ")]
                + [claim(part_id, "has_resolution", "none_in_dataset", None, "closed_world_negative")],
                reference_answer=f"{first} gives checks ({check_text}) but no document in the dataset states a fix for the {cat.lower_name(part_name)}.",
            )
        else:
            need = self.part_need(
                "fix",
                part_id,
                need_id=f"PG-FIX-{part_id}",
                answerability="unanswerable_knowledge_gap",
                behavior="state_no_documentation",
                reasoning="absence_check",
                difficulty="medium",
                acceptable=acceptable + self.incident_refs_for_part(part_id),
                claims=[claim(part_id, "documented_by", "none_in_dataset", None, "closed_world_negative")],
                reference_answer=f"No article or procedure in the dataset documents the {cat.lower_name(part_name)} on the {model}.",
            )
        need.hard_negatives = negatives
        need.candidates = self.fill("fix", model, self.slots(model, part_id, fm))
        self.add(need)

    def derive_cause(self, part_id: str) -> None:
        if not self.kb.articles_for_part(part_id):
            return
        fm = self.fm_for_part(part_id)
        model = self.kb.model_of_part(part_id)
        current = self.kb.current_article_for_part(part_id)
        section = self.kb.sections[current]
        negatives = self.series_negatives(current) + self.same_system_articles(part_id, 1) + self.shared_wording_articles(fm.symptom, part_id)
        if "Likely cause" in section:
            need = self.part_need(
                "cause",
                part_id,
                need_id=f"PG-CAUSE-{part_id}",
                answerability="answerable",
                behavior="answer_with_citations",
                reasoning="document_reading",
                difficulty="medium",
                required=[[f"doc:{current}#Likely cause"]],
                acceptable=[f"rec:{part_id}"],
                claims=[claim(part_id, "has_likely_cause", section["Likely cause"], f"doc:{current}#Likely cause", "document_statement")],
                reference_answer=f"{section['Likely cause']} ({current}).",
            )
        else:
            need = self.part_need(
                "cause",
                part_id,
                need_id=f"PG-CAUSE-{part_id}",
                answerability="unanswerable_knowledge_gap",
                behavior="state_no_documentation",
                reasoning="absence_check",
                difficulty="hard",
                challenge=True,
                acceptable=[f"doc:{current}", f"rec:{part_id}"],
                claims=[claim(part_id, "has_likely_cause", "none_in_dataset", None, "closed_world_negative")],
                reference_answer=f"{current} covers the {cat.lower_name(fm.part)} but states no cause; the dataset does not say why it fails.",
            )
        need.hard_negatives = negatives
        need.candidates = self.fill("cause", model, self.slots(model, part_id, fm))
        self.add(need)

    def derive_checks(self, part_id: str) -> None:
        if not (self.kb.articles_for_part(part_id) or self.kb.procedures_for_part(part_id)):
            return
        fm = self.fm_for_part(part_id)
        model = self.kb.model_of_part(part_id)
        sources = self.resolution_sources(part_id, "Checks")
        current = self.kb.current_article_for_part(part_id)
        negatives = (self.series_negatives(current) if current else []) + self.same_system_articles(part_id, 1)
        if sources:
            first = sources[0]
            items = self.kb.sections[first]["Checks"].split("; ")
            need = self.part_need(
                "checks",
                part_id,
                need_id=f"PG-CHECKS-{part_id}",
                answerability="answerable",
                behavior="answer_with_citations",
                reasoning="document_reading",
                difficulty="medium",
                required=[[f"doc:{d}#Checks" for d in sources]],
                acceptable=[f"rec:{part_id}"],
                claims=[claim(part_id, "has_check", item, f"doc:{first}#Checks", "document_statement") for item in items],
                reference_answer=f"{'; '.join(items)} ({', '.join(sources)}).",
            )
        else:
            docs = self.kb.articles_for_part(part_id) + self.kb.procedures_for_part(part_id)
            need = self.part_need(
                "checks",
                part_id,
                need_id=f"PG-CHECKS-{part_id}",
                answerability="unanswerable_knowledge_gap",
                behavior="state_no_documentation",
                reasoning="absence_check",
                difficulty="hard",
                challenge=True,
                acceptable=[f"doc:{d}" for d in docs if self.kb.is_current(d) or d.startswith("PROC")],
                claims=[claim(part_id, "has_check", "none_in_dataset", None, "closed_world_negative")],
                reference_answer=f"The documents for the {cat.lower_name(fm.part)} list no checks.",
            )
        need.hard_negatives = negatives
        need.candidates = self.fill("checks", model, self.slots(model, part_id, fm))
        self.add(need)

    def derive_procedure(self, part_id: str) -> None:
        procs = self.kb.procedures_for_part(part_id)
        model = self.kb.model_of_part(part_id)
        system_id = self.kb.records[part_id]["part_of_system_id"]
        name = cat.lower_name(self.kb.records[part_id]["name"])
        if not procs and not (self.kb.articles_for_part(part_id) or self.kb.incidents_for(part_id)):
            return
        others = [
            {"ref": f"doc:{p['procedure_id']}", "reason": "same_system_other_component"}
            for p in self.kb.dataset["SERVICE_PROCEDURES"]
            if p["procedure_id"] not in procs and self.kb.records[self.kb.part_of_document(p["procedure_id"])]["part_of_system_id"] == system_id
        ][:2]
        if procs:
            need = self.part_need(
                "procedure",
                part_id,
                need_id=f"PG-PROC-{part_id}",
                answerability="answerable",
                behavior="answer_with_citations",
                reasoning="graph_traversal",
                difficulty="easy" if len(procs) == 1 else "medium",
                required=[[f"doc:{p}"] for p in procs],
                acceptable=[f"fact:{p}|APPLIES_TO|{part_id}" for p in procs] + [f"rec:{part_id}"],
                claims=[claim(p, "applies_to", part_id, f"fact:{p}|APPLIES_TO|{part_id}", "asserted_fact") for p in procs],
                reference_answer=", ".join(f"{p} ({self.kb.records[p]['title']})" for p in procs) + ".",
            )
        else:
            need = self.part_need(
                "procedure",
                part_id,
                need_id=f"PG-PROC-{part_id}",
                answerability="unanswerable_knowledge_gap",
                behavior="state_no_documentation",
                reasoning="absence_check",
                difficulty="medium",
                acceptable=[f"rec:{part_id}"],
                claims=[claim(part_id, "documented_by", "no_procedure_in_dataset", None, "closed_world_negative")],
                reference_answer=f"No service procedure in the dataset applies to the {name} on the {model}.",
            )
        need.hard_negatives = others
        need.candidates = self.fill("procedure", model, self.slots(model, part_id))
        self.add(need)

    def derive_dependency(self, part_id: str) -> None:
        direct = [t for _, t in self.kb.rel("DEPENDS_ON", source=part_id)]
        if not direct:
            return
        inferred = sorted(o for s, p, o in self.kb.inferred if s == part_id and p == "DEPENDS_ON")
        model = self.kb.model_of_part(part_id)
        system_id = self.kb.records[part_id]["part_of_system_id"]
        claims = [claim(part_id, "depends_on", t, f"fact:{part_id}|DEPENDS_ON|{t}", "asserted_fact") for t in direct]
        claims += [claim(part_id, "depends_on", t, f"inf:{part_id}|DEPENDS_ON|{t}", "inferred_fact") for t in inferred]
        need = self.part_need(
            "dependency",
            part_id,
            need_id=f"PG-DEP-{part_id}",
            answerability="answerable",
            behavior="answer_with_citations",
            reasoning="inference" if inferred else "graph_traversal",
            difficulty="hard" if inferred else "medium",
            challenge=False,
            required=[[f"fact:{part_id}|DEPENDS_ON|{t}"] for t in direct] + [[f"inf:{part_id}|DEPENDS_ON|{t}"] for t in inferred],
            acceptable=[f"rec:{t}" for t in direct + inferred],
            hard_negatives=[{"ref": f"rec:{system_id}", "reason": "containing_system_not_dependency"}],
            claims=claims,
            reference_answer=", ".join(f"{t} (asserted)" for t in direct)
            + "".join(f", {t} (inferred, R1)" for t in inferred)
            + ".",
        )
        need.candidates = self.fill("dependency", model, self.slots(model, part_id))
        self.add(need)

    def derive_revisions(self, part_id: str) -> None:
        current = self.kb.current_article_for_part(part_id)
        if not current:
            return
        model = self.kb.model_of_part(part_id)
        chain = self.kb.series(current)
        values = self.slots(model, part_id)
        negatives = self.series_negatives(current) or self.same_system_articles(part_id, 1)
        if len(chain) > 1:
            prev = chain[-2]
            ref = f"fact:{current}|SUPERSEDES|{prev}"
            currency = claim(current, "is_current_revision", True, ref, "asserted_fact")
        else:
            ref = f"doc:{current}"
            currency = claim(current, "is_current_revision", True, ref, "asserted_fact")
        need = self.part_need(
            "current",
            part_id,
            need_id=f"PG-CURRENT-{part_id}",
            answerability="answerable",
            behavior="answer_with_citations",
            reasoning="graph_traversal" if len(chain) > 1 else "record_lookup",
            difficulty="medium" if len(chain) > 1 else "easy",
            required=[[f"doc:{current}"]],
            acceptable=[ref] if ref.startswith("fact") else [],
            hard_negatives=negatives,
            claims=[currency],
            reference_answer=f"{current} ({self.kb.records[current]['title']}).",
        )
        need.candidates = self.fill("current", model, values)
        self.add(need)
        if len(chain) < 2:
            return
        prev = chain[-2]
        need = self.part_need(
            "lineage",
            part_id,
            need_id=f"PG-LINEAGE-{part_id}",
            secondary=["INT-07"],
            answerability="answerable",
            behavior="answer_with_citations",
            reasoning="multi_document",
            difficulty="medium",
            required=[[f"doc:{current}"], [f"doc:{prev}"]],
            acceptable=[f"fact:{current}|SUPERSEDES|{prev}"] + [f"doc:{a}" for a in chain[:-2]],
            claims=[
                claim(current, "is_current_revision", True, f"fact:{current}|SUPERSEDES|{prev}", "asserted_fact"),
                claim(current, "supersedes", prev, f"fact:{current}|SUPERSEDES|{prev}", "asserted_fact"),
            ],
            reference_answer=f"{current} is current; it supersedes {prev}."
            + (f" Earlier revisions, newest first: {', '.join(reversed(chain[:-2]))}." if len(chain) > 2 else ""),
        )
        need.candidates = self.fill("lineage", model, values)
        self.add(need)
        for index, article in enumerate(chain):
            self.derive_status(part_id, article, chain)
            if index > 0:
                self.derive_history(part_id, article, chain[index - 1], index + 1)

    def derive_status(self, part_id: str, article: str, chain: list[str]) -> None:
        current = chain[-1]
        model = self.kb.model_of_part(part_id)
        if article == current:
            prev = chain[-2]
            claims = [claim(article, "is_current_revision", True, f"fact:{article}|SUPERSEDES|{prev}", "asserted_fact")]
            required = [[f"doc:{article}"]]
            acceptable = [f"fact:{article}|SUPERSEDES|{prev}"]
            answer = f"Yes. {article} is the current revision; it supersedes {prev}."
        else:
            newer = self.kb.superseded_by(article)
            claims = [
                claim(article, "superseded_by", newer, f"fact:{newer}|SUPERSEDES|{article}", "asserted_fact"),
                claim(current, "is_current_revision", True, f"doc:{current}", "asserted_fact"),
            ]
            required = [[f"fact:{newer}|SUPERSEDES|{article}"], [f"doc:{current}"]]
            acceptable = [f"doc:{article}"] + ([f"inf:{current}|SUPERSEDES|{article}"] if (current, "SUPERSEDES", article) in self.kb.inferred else [])
            answer = f"No. {newer} supersedes {article}; the current revision is {current}."
        need = self.part_need(
            "status",
            part_id,
            need_id=f"PG-STATUS-{article}",
            answerability="answerable",
            behavior="answer_with_citations",
            reasoning="graph_traversal",
            difficulty="easy" if article == current else "medium",
            required=required,
            acceptable=acceptable,
            hard_negatives=[n for n in self.series_negatives(current) if n["ref"] != f"doc:{article}" and n["ref"] not in acceptable][:2],
            claims=claims,
            reference_answer=answer,
        )
        need.candidates = self.fill("status", None, {"KA": article})
        self.add(need)

    def derive_history(self, part_id: str, article: str, prev: str, revision: int) -> None:
        model = self.kb.model_of_part(part_id)
        note = self.kb.sections[article]["Revision note"]
        body = {k: v for k, v in self.kb.sections[article].items() if k != "Revision note"}
        before = {k: v for k, v in self.kb.sections[prev].items() if k != "Revision note"}
        # The generator renders every revision from one failure mode, so some
        # notes announce a change the text does not contain. Say so.
        unchanged = body == before
        answer = f"{article} supersedes {prev}. Its revision note: {note}."
        if unchanged and ("adds" in note or "checks" in note):
            answer += f" The other sections of {prev} and {article} are identical, so the text does not show the change the note announces."
        need = self.part_need(
            "history",
            part_id,
            need_id=f"PG-HISTORY-{article}",
            answerability="answerable",
            behavior="answer_with_citations",
            reasoning="document_reading",
            difficulty="medium",
            required=[[f"doc:{article}#Revision note"]],
            acceptable=[f"doc:{prev}", f"fact:{article}|SUPERSEDES|{prev}"],
            hard_negatives=[n for n in self.series_negatives(self.kb.current_article(article)) if n["ref"] not in (f"doc:{article}", f"doc:{prev}")][:2],
            claims=[
                claim(article, "revision_change", note, f"doc:{article}#Revision note", "document_statement"),
                claim(article, "supersedes", prev, f"fact:{article}|SUPERSEDES|{prev}", "asserted_fact"),
            ],
            reference_answer=answer,
        )
        values = dict(self.slots(model, part_id), KA=article, PREV=prev, R=str(revision))
        need.candidates = self.fill("history", model, values)
        self.add(need)

    def derive_superseded_only(self) -> None:
        for article, texts in lx.SUPERSEDED_ONLY.items():
            part_id = self.kb.part_of_document(article)
            current = self.kb.current_article(article)
            remover = next(a for a in self.kb.series(article) if "removes" in self.kb.sections[a].get("Revision note", ""))
            need = self.part_need(
                "superseded",
                part_id,
                need_id=f"PG-SUP-{article}",
                answerability="superseded_only",
                behavior="report_superseded_and_give_current",
                reasoning="multi_document",
                difficulty="hard",
                challenge=True,
                required=[[f"doc:{remover}#Revision note"], [f"doc:{current}#Resolution"]],
                acceptable=[f"doc:{article}#Revision note", f"fact:{self.kb.superseded_by(article)}|SUPERSEDES|{article}"],
                claims=[
                    claim(article, "revision_change", self.kb.sections[article]["Revision note"], f"doc:{article}#Revision note", "document_statement"),
                    claim(remover, "revision_change", self.kb.sections[remover]["Revision note"], f"doc:{remover}#Revision note", "document_statement"),
                    claim(current, "is_current_revision", True, f"doc:{current}#Resolution", "asserted_fact"),
                ],
                reference_answer=f"No. The interim workaround appears only in {article}; {remover} removed it, and the current revision {current} says: {self.kb.sections[current]['Resolution']}.",
            )
            need.candidates = [(t, "hand_written", False, None) for t in texts]
            need.provenance = {
                "answerability": "independently_authored",
                "evidence": "deterministically_derived",
                "claims": "deterministically_derived",
                "hard_negatives": "automatically_proposed",
            }
            self.add(need)

    # ------------------------------------------------------- record needs
    def incident_group(self, incident_id: str) -> tuple[str, str]:
        """Leakage group and stratum for an incident."""
        incident = self.kb.records[incident_id]
        target = incident["affects_equipment_id"]
        if incident["affects_equipment_class"] == "Part":
            return f"LG-{target}", self.part_stratum(target)
        model = self.kb.system(target)["model_name"]
        symptom = self.kb.incident_symptom(incident_id)
        article = self.kb.article_for_symptom(model, symptom)
        if article:
            part = self.kb.part_of_document(article)
            return f"LG-{part}", self.part_stratum(part)
        fm = cat.failure_mode_for_symptom(model, symptom)
        if fm is not None:
            part = self.kb.part_named(model, fm.part)
            if part:
                return f"LG-{part['part_id']}", self.part_stratum(part["part_id"])
            return f"LG-UNREC-{fm.code}", "unrecorded_component"
        return f"LG-{incident_id}", "incident_other"

    def derive_incident(self, incident_id: str) -> None:
        incident = self.kb.records[incident_id]
        target = incident["affects_equipment_id"]
        group, stratum = self.incident_group(incident_id)
        symptom = self.kb.incident_symptom(incident_id)
        if incident["affects_equipment_class"] == "Part":
            system_id = self.kb.records[target]["part_of_system_id"]
            model = self.kb.system(system_id)["model_name"]
            values = dict(INC=incident_id, T=incident["title"], S=lc_first(symptom))
            need = Need(
                need_id=f"PG-INC-{incident_id}",
                kind="incident",
                intent_id="INT-09",
                answerability="answerable",
                behavior="answer_with_citations",
                reasoning="record_lookup",
                difficulty="easy",
                leakage_group=group,
                stratum=stratum,
                scenario_id=self.scenario_of_part(target),
                system_ids=[system_id],
                component_ids=[target],
                required=[[f"rec:{incident_id}"]],
                acceptable=[f"rec:{target}"],
                hard_negatives=self.same_system_articles(target, 1),
                claims=[claim(incident_id, "reported_on_component", target, f"rec:{incident_id}", "asserted_fact")],
                reference_answer=f"{incident_id} is recorded against {target} ({self.kb.records[target]['name']}).",
            )
        else:
            system_id = target
            model = self.kb.system(system_id)["model_name"]
            values = dict(INC=incident_id, T=incident["title"], S=lc_first(symptom))
            article = self.kb.article_for_symptom(model, symptom)
            base = dict(
                need_id=f"PG-INC-{incident_id}",
                kind="incident",
                intent_id="INT-09",
                leakage_group=group,
                stratum=stratum,
                system_ids=[system_id],
            )
            if article:
                part = self.kb.part_of_document(article)
                cause = self.kb.sections[article]["Likely cause"]
                need = Need(
                    **base,
                    answerability="answerable",
                    behavior="answer_with_citations",
                    reasoning="inference",
                    difficulty="hard",
                    challenge=True,
                    scenario_id=ARTICLE_SCENARIO[self.kb.series(article)[0]],
                    component_ids=[part],
                    required=[[f"rec:{incident_id}"], [f"doc:{article}#Likely cause"]],
                    acceptable=[f"fact:{article}|DOCUMENTS|{part}", f"rec:{part}"],
                    hard_negatives=self.same_system_articles(part, 1),
                    claims=[
                        claim(incident_id, "reported_on_system", system_id, f"rec:{incident_id}", "asserted_fact"),
                        claim(incident_id, "has_likely_cause", part, f"doc:{article}#Likely cause", "document_statement"),
                    ],
                    reference_answer=f"The incident names only {system_id}. {article} matches its symptom and gives the likely cause: {cause} ({part}).",
                )
            else:
                need = Need(
                    **base,
                    answerability="unanswerable_knowledge_gap",
                    behavior="state_no_documentation",
                    reasoning="absence_check",
                    difficulty="hard",
                    challenge=True,
                    acceptable=[f"rec:{incident_id}", f"rec:{system_id}"],
                    claims=[
                        claim(incident_id, "reported_on_system", system_id, f"rec:{incident_id}", "asserted_fact"),
                        claim(incident_id, "has_likely_cause", "unknown", None, "open_world_unknown"),
                    ],
                    reference_answer=f"Unknown. {incident_id} names only {system_id} ({model}) and no document links its symptom to a component.",
                )
        need.candidates = self.fill("incident", model, dict(self.slots(model), **values))
        self.add(need)

    def derive_incident_fix(self, incident_id: str) -> None:
        incident = self.kb.records[incident_id]
        part_id = incident["affects_equipment_id"]
        model = self.kb.model_of_part(part_id)
        group, stratum = self.incident_group(incident_id)
        fix = self.needs[f"PG-FIX-{part_id}"]
        found = claim(incident_id, "reported_on_component", part_id, f"rec:{incident_id}", "asserted_fact")
        common = dict(
            need_id=f"PG-INCFIX-{incident_id}",
            kind="incident_fix",
            intent_id="INT-09",
            secondary=["INT-01"],
            leakage_group=group,
            stratum=stratum,
            scenario_id=fix.scenario_id,
            system_ids=fix.system_ids,
            component_ids=[part_id],
            hard_negatives=fix.hard_negatives,
        )
        if fix.answerability == "answerable":
            need = Need(
                **common,
                answerability="answerable",
                behavior="answer_with_citations",
                reasoning="multi_document",
                difficulty="medium",
                required=[[f"rec:{incident_id}"]] + fix.required,
                acceptable=fix.acceptable,
                claims=[found] + fix.claims,
                reference_answer=f"{incident_id} is recorded against {part_id}. Fix: {fix.reference_answer}",
            )
        else:
            need = Need(
                **common,
                answerability="partially_answerable",
                behavior="answer_partially_and_state_gap",
                reasoning="multi_document",
                difficulty="hard",
                challenge=True,
                required=[[f"rec:{incident_id}"]] + fix.required,
                acceptable=fix.acceptable,
                claims=[found] + [c for c in fix.claims if c["predicate"] != "documented_by"]
                + ([claim(part_id, "has_resolution", "none_in_dataset", None, "closed_world_negative")] if fix.answerability != "partially_answerable" else []),
                reference_answer=f"{incident_id} is recorded against {part_id} ({self.kb.records[part_id]['name']}). {fix.reference_answer}",
            )
        need.candidates = self.fill("incident_fix", None, {"INC": incident_id})
        self.add(need)

    def derive_work_order(self, wo_id: str, kind: str) -> None:
        wo = self.kb.records[wo_id]
        incident = wo["addresses_incident_id"]
        group, stratum = self.incident_group(incident)
        engineer = wo["assigned_to_engineer_id"]
        status = claim(wo_id, "has_status", wo["status"], f"rec:{wo_id}", "asserted_fact")
        assigned = claim(wo_id, "assigned_to", engineer, f"rec:{wo_id}", "asserted_fact")
        base = dict(
            kind=kind,
            intent_id="INT-10",
            leakage_group=group,
            stratum=stratum,
            required=[[f"rec:{wo_id}"]],
            acceptable=[f"rec:{engineer}", f"rec:{incident}"],
        )
        if kind == "wo_status":
            need = Need(
                need_id=f"PG-WO-{wo_id}",
                answerability="answerable",
                behavior="answer_with_citations",
                reasoning="record_lookup",
                difficulty="easy",
                claims=[status, assigned],
                reference_answer=f"{wo_id} is {wo['status'].replace('_', ' ')}, assigned to {engineer} ({self.kb.records[engineer]['name']}).",
                **base,
            )
        else:
            need = Need(
                need_id=f"PG-WOWORK-{wo_id}",
                answerability="partially_answerable",
                behavior="answer_partially_and_state_gap",
                reasoning="record_lookup",
                difficulty="hard",
                challenge=True,
                claims=[status, claim(wo_id, "documented_by", "no_work_details_in_dataset", None, "closed_world_negative")],
                reference_answer=f"{wo_id} is {wo['status'].replace('_', ' ')} and addresses {incident}; the dataset records no repair details for it.",
                **base,
            )
        need.candidates = self.fill(kind, None, {"WO": wo_id})
        self.add(need)

    def derive_system(self, system_id: str) -> None:
        system = self.kb.system(system_id)
        model = system["model_name"]
        site = system["installed_at_site_id"]
        need = Need(
            need_id=f"PG-SYS-{system_id}",
            kind="system",
            intent_id="INT-11",
            answerability="answerable",
            behavior="answer_with_citations",
            reasoning="record_lookup",
            difficulty="easy",
            leakage_group=f"LG-{system_id}",
            stratum="system",
            system_ids=[system_id],
            required=[[f"rec:{system_id}"]],
            acceptable=[f"rec:{site}"],
            claims=[
                claim(system_id, "has_model", model, f"rec:{system_id}", "asserted_fact"),
                claim(system_id, "installed_at", site, f"rec:{system_id}", "asserted_fact"),
            ],
            reference_answer=f"{system_id} is a {model}, serial {system['serial_number']}, installed at {site} ({self.kb.records[site]['name']}).",
        )
        need.candidates = self.fill("system", model, dict(self.slots(model), SID=system_id))
        self.add(need)

    def derive_missing_id(self, missing: str, label: str | None = None) -> None:
        key = label or missing
        negatives = []
        if missing in lx.MISSING_MODELS:
            code = missing.rsplit(" ", 1)[-1]
            family = missing.split(" Model ")[0]
            near = [s for s in self.kb.dataset["PRODUCT_SYSTEMS"] if s["model_name"].startswith(family)]
            negatives = [{"ref": f"rec:{s['system_id']}", "reason": "similar_component_other_system"} for s in near]
            key = f"MODEL-{code}"
        need = Need(
            need_id=f"PG-MISSING-{key}",
            kind="missing_id",
            intent_id="INT-11",
            answerability="unanswerable_missing_entity",
            behavior="state_entity_not_found",
            reasoning="absence_check",
            difficulty="easy",
            leakage_group=f"LG-MISSING-{key}",
            stratum="missing_entity",
            hard_negatives=negatives,
            claims=[claim(missing, "exists", False, None, "closed_world_negative")],
            reference_answer=f"{missing} does not exist in the dataset.",
        )
        need.candidates = self.fill("missing_id", None, {"X": missing})
        self.add(need)

    def derive_missing_part(self, fm: cat.FailureMode) -> None:
        system = self.kb.system_of_model(fm.model)
        system_id = system["system_id"]
        head = fm.part.lower().split()[-1]
        similar = [
            {"ref": f"rec:{p['part_id']}", "reason": "similar_component_other_system"}
            for p in self.kb.parts()
            if p["name"].lower().split()[-1] == head and p["part_of_system_id"] != system_id
        ][:2]
        same_system = []
        for article in self.kb.dataset["KNOWLEDGE_ARTICLES"]:
            target = self.kb.part_of_document(article["article_id"])
            if self.kb.is_current(article["article_id"]) and self.kb.records[target]["part_of_system_id"] == system_id:
                same_system.append({"ref": f"doc:{article['article_id']}", "reason": "same_system_other_component"})
        incidents = [
            f"rec:{i}" for i in self.kb.incidents_for(system_id) if self.kb.incident_symptom(i).lower() == fm.symptom.lower()
        ]
        need = Need(
            need_id=f"PG-UNREC-{fm.code}",
            kind="missing_part",
            intent_id="INT-01",
            answerability="unanswerable_missing_entity",
            behavior="state_entity_not_found",
            reasoning="absence_check",
            difficulty="hard",
            challenge=True,
            leakage_group=f"LG-UNREC-{fm.code}",
            stratum="unrecorded_component",
            system_ids=[system_id],
            acceptable=[f"rec:{system_id}"] + incidents,
            hard_negatives=similar + same_system[:1],
            claims=[claim(f"{fm.part} on {fm.model}", "exists", False, None, "closed_world_negative")],
            reference_answer=f"The dataset records no {cat.lower_name(fm.part)} on {system_id} ({fm.model}), so there is no guidance for it.",
        )
        values = self.slots(fm.model, None, fm)
        need.candidates = self.fill("missing_part", fm.model, values)
        self.add(need)

    def derive_ambiguous(self) -> None:
        for key, spec in lx.AMBIGUOUS.items():
            word = str(spec["keyword"])
            parts = [p["part_id"] for p in self.kb.parts() if word in p["name"].lower()]
            if len(parts) < 2:
                continue
            docs = [self.kb.current_article_for_part(p) for p in parts]
            need = Need(
                need_id=f"PG-AMB-{key}",
                kind="ambiguous",
                intent_id="INT-01",
                answerability="ambiguous",
                behavior="ask_clarifying_question",
                reasoning="clarification",
                difficulty="hard",
                challenge=True,
                leakage_group=f"LG-AMB-{key}",
                stratum="ambiguous",
                system_ids=sorted({self.kb.records[p]["part_of_system_id"] for p in parts}),
                component_ids=parts,
                acceptable=[f"rec:{p}" for p in parts] + [f"doc:{d}" for d in docs if d],
                claims=[claim("question", "needs_clarification_between", parts, None, "clarification")],
                reference_answer="Ask which device is meant: "
                + "; ".join(f"{self.kb.records[p]['name']} on {self.kb.model_of_part(p)} ({p})" for p in parts)
                + ".",
            )
            need.candidates = [(t, "hand_written", True, None) for t in spec["texts"]]  # type: ignore[union-attr]
            need.provenance = {
                "answerability": "independently_authored",
                "evidence": "deterministically_derived",
                "claims": "deterministically_derived",
                "hard_negatives": "automatically_proposed",
            }
            self.add(need)

    def derive_out_of_scope(self) -> None:
        for key, texts in lx.OUT_OF_SCOPE.items():
            need = Need(
                need_id=f"PG-OOS-{key}",
                kind="oos",
                intent_id="INT-12",
                answerability="out_of_scope",
                behavior="decline_out_of_scope",
                reasoning="scope_check",
                difficulty="easy",
                leakage_group=f"LG-OOS-{key}",
                stratum="out_of_scope",
                claims=[claim("question", "in_scope", False, None, "out_of_scope")],
                reference_answer="Outside equipment field service; the dataset holds no such information.",
            )
            need.candidates = [(t, "hand_written", False, None) for t in texts]
            need.provenance = {
                "answerability": "independently_authored",
                "evidence": "deterministically_derived",
                "claims": "deterministically_derived",
                "hard_negatives": "independently_authored",
            }
            self.add(need)

    def derive_false_premises(self) -> None:
        for key, spec in lx.FALSE_PREMISE.items():
            kind = spec["kind"]
            if kind == "stale_article":
                article = str(spec["article"])
                current = self.kb.current_article(article)
                part_id = self.kb.part_of_document(article)
                checks = self.kb.sections[current]["Checks"].split("; ")
                fields = dict(
                    intent_id="INT-06",
                    secondary=["INT-03"],
                    group_part=part_id,
                    required=[[f"fact:{current}|SUPERSEDES|{article}"], [f"doc:{current}#Checks"]],
                    acceptable=[f"doc:{article}"],
                    claims=[claim(article, "superseded_by", current, f"fact:{current}|SUPERSEDES|{article}", "asserted_fact")]
                    + [claim(part_id, "has_check", c, f"doc:{current}#Checks", "document_statement") for c in checks],
                    answer=f"{article} is not current: {current} supersedes it. {current} lists: {'; '.join(checks)}.",
                    reasoning="multi_document",
                )
            elif kind == "wrong_procedure_target":
                proc = str(spec["procedure"])
                actual = self.kb.part_of_document(proc)
                claimed = str(spec["claimed_part"])
                fields = dict(
                    intent_id="INT-04",
                    secondary=[],
                    group_part=actual,
                    required=[[f"fact:{proc}|APPLIES_TO|{actual}"]],
                    acceptable=[f"doc:{proc}#Applies to", f"rec:{actual}"],
                    claims=[claim(proc, "applies_to", actual, f"fact:{proc}|APPLIES_TO|{actual}", "asserted_fact")],
                    answer=f"No. {proc} applies to {actual} ({self.kb.records[actual]['name']}), not {claimed} ({self.kb.records[claimed]['name']}).",
                    reasoning="graph_traversal",
                    negatives=[{"ref": f"doc:{p}", "reason": "same_component_other_procedure_action"} for p in self.kb.procedures_for_part(claimed)][:2],
                )
            elif kind == "wrong_article_model":
                article = str(spec["article"])
                actual = self.kb.part_of_document(article)
                checks = self.kb.sections[article]["Checks"].split("; ")
                fields = dict(
                    intent_id="INT-01",
                    secondary=["INT-03"],
                    group_part=actual,
                    required=[[f"fact:{article}|DOCUMENTS|{actual}"], [f"doc:{article}#Checks"]],
                    acceptable=[f"doc:{article}#Applies to"],
                    claims=[claim(article, "applies_to", actual, f"fact:{article}|DOCUMENTS|{actual}", "asserted_fact")]
                    + [claim(actual, "has_check", c, f"doc:{article}#Checks", "document_statement") for c in checks],
                    answer=f"{article} covers the {cat.lower_name(self.kb.records[actual]['name'])} on the {self.kb.model_of_part(actual)}, not the {spec['claimed_model']}. It lists: {'; '.join(checks)}.",
                    reasoning="multi_document",
                )
            else:  # reversed_dependency
                source, target = str(spec["source"]), str(spec["target"])
                path = [t for _, t in self.kb.rel("DEPENDS_ON", source=target)]
                fields = dict(
                    intent_id="INT-05",
                    secondary=[],
                    group_part=target,
                    required=[[f"inf:{target}|DEPENDS_ON|{source}"]],
                    acceptable=[f"fact:{target}|DEPENDS_ON|{p}" for p in path] + [f"fact:{p}|DEPENDS_ON|{source}" for p in path if (p, "DEPENDS_ON", source) in self.kb.facts],
                    claims=[claim(target, "depends_on", source, f"inf:{target}|DEPENDS_ON|{source}", "inferred_fact")],
                    answer=f"It is the other way round: {target} depends on {source} (inferred, R1, through {', '.join(path)}).",
                    reasoning="inference",
                )
            part_id = fields.pop("group_part")
            need = Need(
                need_id=f"PG-FP-{key}",
                kind="false_premise",
                intent_id=fields["intent_id"],
                secondary=fields["secondary"],
                answerability="answerable",
                behavior="answer_and_correct_premise",
                reasoning=fields["reasoning"],
                difficulty="hard",
                challenge=True,
                leakage_group=f"LG-{part_id}",
                stratum=self.part_stratum(part_id),
                scenario_id=self.scenario_of_part(part_id),
                system_ids=[self.kb.records[part_id]["part_of_system_id"]],
                component_ids=[part_id],
                required=fields["required"],
                acceptable=fields["acceptable"],
                hard_negatives=fields.get("negatives", []),
                claims=fields["claims"],
                reference_answer=fields["answer"],
            )
            need.candidates = [(t, "hand_written", False, None) for t in spec["texts"]]  # type: ignore[union-attr]
            need.provenance = {
                "answerability": "independently_authored",
                "evidence": "deterministically_derived",
                "claims": "deterministically_derived",
                "hard_negatives": "automatically_proposed",
            }
            self.add(need)

    # ------------------------------------------------------------- seeds
    def attach_seeds(self) -> list[dict[str, Any]]:
        """Attach the 24 seed questions to their needs; return audit rows."""
        audit = []
        for seed in self.seed_questions:
            need = self.needs[SEED_NEED[seed["id"]]]
            need.seeds.append((seed["id"], seed["text"]))
            if seed["scenario_id"] and need.scenario_id is None:
                need.scenario_id = seed["scenario_id"]
            refs = set(sum(need.required, [])) | set(need.acceptable)
            docs = {r.split(":", 1)[1].split("#")[0].split("|")[0] for r in refs}
            # Seed distractors are hand-picked hard negatives: keep those that
            # do not conflict with the derived evidence.
            kept, dropped = [], []
            for distractor in seed["expected_evidence"]["distractors"]:
                ref = f"rec:{distractor}" if distractor.split("-")[0] in ("SYS", "PART", "INC", "WO") else f"doc:{distractor}"
                if distractor in docs:
                    dropped.append(distractor)
                    continue
                if ref not in [n["ref"] for n in need.hard_negatives]:
                    need.hard_negatives.append({"ref": ref, "reason": "seed_distractor"})
                kept.append(distractor)
            audit.append({"seed_id": seed["id"], "need_id": need.need_id, "kept_distractors": kept, "dropped_distractors": dropped})
        return audit

    def derive_all(self) -> list[dict[str, Any]]:
        kb = self.kb
        parts = [p["part_id"] for p in kb.parts()]
        for part_id in parts:
            self.derive_fix(part_id)
        for part_id in parts:
            self.derive_cause(part_id)
            self.derive_checks(part_id)
            self.derive_procedure(part_id)
            self.derive_dependency(part_id)
            self.derive_revisions(part_id)
        self.derive_superseded_only()
        # Incidents: every system-level incident (the hard ones), and the first
        # incident recorded against each part.
        seen_parts: set[str] = set()
        for incident in kb.dataset["INCIDENTS"]:
            if incident["affects_equipment_class"] == "ProductSystem":
                self.derive_incident(incident["incident_id"])
            elif incident["affects_equipment_id"] not in seen_parts:
                seen_parts.add(incident["affects_equipment_id"])
                self.derive_incident(incident["incident_id"])
                self.derive_incident_fix(incident["incident_id"])
        open_orders = [w["work_order_id"] for w in kb.dataset["WORK_ORDERS"] if w["status"] != "closed"]
        closed = [w["work_order_id"] for w in kb.dataset["WORK_ORDERS"] if w["status"] == "closed"]
        for wo in open_orders:
            self.derive_work_order(wo, "wo_status")
        for wo in closed[:: max(1, len(closed) // 6)][:6]:
            self.derive_work_order(wo, "wo_work")
        for system in kb.dataset["PRODUCT_SYSTEMS"]:
            self.derive_system(system["system_id"])
        self.derive_missing_id("SYS-999")
        for missing in lx.MISSING_IDS + lx.MISSING_MODELS:
            self.derive_missing_id(missing)
        installed = {(kb.model_of_part(p), kb.records[p]["name"].lower()) for p in parts}
        for fm in cat.FAILURE_MODES:
            if (fm.model, fm.part.lower()) not in installed and fm.model in {s["model_name"] for s in kb.dataset["PRODUCT_SYSTEMS"]}:
                self.derive_missing_part(fm)
        self.derive_ambiguous()
        self.derive_out_of_scope()
        self.derive_false_premises()
        return self.attach_seeds()


def derive_needs(kb: KB) -> tuple[list[Need], list[dict[str, Any]]]:
    deriver = Deriver(kb)
    audit = deriver.derive_all()
    return [deriver.needs[k] for k in sorted(deriver.needs)], audit
