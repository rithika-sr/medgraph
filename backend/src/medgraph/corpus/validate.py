"""Validation rules for the question corpus (QC-01 to QC-24).

Each rule returns Violations in the same shape as medgraph.validation, so the
two validators report alike. Rules run over parsed corpus files; none of them
edits anything. The rule list and the failure each one catches are in
docs/evaluation/EVALUATION_PROTOCOL.md.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from typing import Any

from medgraph import scenarios as cat
from medgraph.corpus import contract as ct
from medgraph.corpus.build import compute_fingerprints, trigrams, similarity
from medgraph.corpus.kb import KB, dataset_identity, load_kb
from medgraph.validation import Violation

SEED_COUNT = 24
ID_IN_TEXT = re.compile(r"\b[A-Z]{2,4}-\d{3,4}\b")


def _types_ok(record: dict[str, Any], fields: dict[str, Any]) -> list[str]:
    problems = []
    for name, kind in fields.items():
        if name not in record:
            problems.append(f"missing field {name}")
        elif not isinstance(record[name], kind):
            problems.append(f"field {name} has type {type(record[name]).__name__}")
    extra = set(record) - set(fields)
    if extra:
        problems.append(f"unknown fields {sorted(extra)}")
    return problems


class Checker:
    def __init__(self, corpus: dict[str, Any], kb: KB) -> None:
        self.c = corpus
        self.kb = kb
        self.v: list[Violation] = []
        self.questions = {q.get("question_id"): q for q in corpus["questions"]}
        self.annotations = {a.get("question_id"): a for a in corpus["annotations"]}
        self.splits = {s.get("question_id"): s for s in corpus["splits"]}
        self.intents = {i["intent_id"] for i in corpus["taxonomy"]["intents"]}

    def add(self, rule: str, subject: str, message: str) -> None:
        self.v.append(Violation(rule, subject, message))

    # QC-01 record shape and identifier formats
    def qc01_schema(self) -> None:
        for kind, rows, fields in (
            ("question", self.c["questions"], ct.QUESTION_FIELDS),
            ("annotation", self.c["annotations"], ct.ANNOTATION_FIELDS),
            ("split", self.c["splits"], ct.SPLIT_FIELDS),
        ):
            for row in rows:
                for problem in _types_ok(row, fields):
                    self.add("QC-01", str(row.get("question_id")), f"{kind}: {problem}")
        for q in self.c["questions"]:
            qid = str(q.get("question_id"))
            if not ct.QUESTION_ID.match(qid):
                self.add("QC-01", qid, "question_id does not match QC-NNNNN")
            if not ct.PARAPHRASE_GROUP_ID.match(str(q.get("paraphrase_group_id"))):
                self.add("QC-01", qid, "bad paraphrase_group_id")
            if not str(q.get("text", "")).strip():
                self.add("QC-01", qid, "empty text")
            if q.get("generation_method") not in ct.GENERATION_METHODS:
                self.add("QC-01", qid, f"unknown generation_method {q.get('generation_method')}")
        for s in self.c["splits"]:
            if not ct.LEAKAGE_GROUP_ID.match(str(s.get("leakage_group_id"))):
                self.add("QC-01", str(s.get("question_id")), "bad leakage_group_id")

    # QC-02 unique question ids in every file
    def qc02_unique_ids(self) -> None:
        for name in ("questions", "annotations", "splits"):
            for qid, n in Counter(r.get("question_id") for r in self.c[name]).items():
                if n > 1:
                    self.add("QC-02", str(qid), f"question_id appears {n} times in {name}")

    # QC-03 duplicate text: never across partitions, never within an evaluation partition
    def qc03_duplicate_text(self) -> None:
        seen: dict[str, set[str]] = defaultdict(set)
        per_partition: dict[tuple[str, str], list[str]] = defaultdict(list)
        for q in self.c["questions"]:
            split = self.splits.get(q["question_id"], {}).get("split")
            key = ct.normalize_text(q["text"])
            seen[key].add(split)
            per_partition[(split, key)].append(q["question_id"])
        for key, parts in seen.items():
            if len(parts) > 1:
                self.add("QC-03", key[:40], f"same text in partitions {sorted(map(str, parts))}")
        for (split, key), ids in per_partition.items():
            if split in ct.EVALUATION_PARTITIONS and len(ids) > 1:
                self.add("QC-03", ids[0], f"duplicate text within {split}: {ids}")

    # QC-04 one annotation and one split row per question, nothing orphaned
    def qc04_referential_integrity(self) -> None:
        q, a, s = set(self.questions), set(self.annotations), set(self.splits)
        for qid in sorted(q - a, key=str):
            self.add("QC-04", str(qid), "question has no annotation")
        for qid in sorted(q - s, key=str):
            self.add("QC-04", str(qid), "question has no split row")
        for qid in sorted((a | s) - q, key=str):
            self.add("QC-04", str(qid), "annotation or split row for an unknown question")

    # QC-05 intents exist in the taxonomy
    def qc05_intents(self) -> None:
        for qid, ann in self.annotations.items():
            if ann.get("intent_id") not in self.intents:
                self.add("QC-05", str(qid), f"unknown intent {ann.get('intent_id')}")
            for sec in ann.get("secondary_intent_ids", []):
                if sec not in self.intents or sec == ann.get("intent_id"):
                    self.add("QC-05", str(qid), f"invalid secondary intent {sec}")

    # QC-06 answerability, behaviour, difficulty, reasoning are allowed and consistent
    def qc06_answerability(self) -> None:
        for qid, ann in self.annotations.items():
            ans = ann.get("answerability")
            if ans not in ct.ANSWERABILITY:
                self.add("QC-06", str(qid), f"unknown answerability {ans}")
                continue
            if ann.get("expected_response_behavior") not in ct.BEHAVIOR_FOR_ANSWERABILITY[ans]:
                self.add("QC-06", str(qid), f"behaviour {ann.get('expected_response_behavior')} contradicts {ans}")
            if ann.get("difficulty") not in ct.DIFFICULTY:
                self.add("QC-06", str(qid), "unknown difficulty")
            if ann.get("reasoning_type") not in ct.REASONING_TYPES:
                self.add("QC-06", str(qid), "unknown reasoning_type")
            if ans == "out_of_scope" and ann.get("intent_id") != "INT-12":
                self.add("QC-06", str(qid), "out_of_scope answerability needs intent INT-12")
            if ann.get("intent_id") == "INT-12" and ans != "out_of_scope":
                self.add("QC-06", str(qid), "intent INT-12 must be out_of_scope")

    # QC-07 required evidence presence matches answerability
    def qc07_required_evidence(self) -> None:
        for qid, ann in self.annotations.items():
            ans = ann.get("answerability")
            required = ann.get("required_evidence", [])
            if any(not isinstance(g, list) or not g for g in required):
                self.add("QC-07", str(qid), "required_evidence holds an empty or non-list set")
            if ans in ct.NEEDS_REQUIRED_EVIDENCE and not required:
                self.add("QC-07", str(qid), f"{ans} needs required evidence")
            if ans in ct.FORBIDS_REQUIRED_EVIDENCE and required:
                self.add("QC-07", str(qid), f"{ans} must not name required evidence")
            if ans == "ambiguous":
                options = [c for c in ann.get("expected_structured_claims", []) if c.get("claim_type") == "clarification"]
                if not options or len(options[0].get("object") or []) < 2:
                    self.add("QC-07", str(qid), "ambiguous question needs two or more clarification candidates")

    def _refs(self, ann: dict[str, Any]) -> list[str]:
        refs = [r for g in ann.get("required_evidence", []) for r in g]
        refs += list(ann.get("acceptable_evidence", []))
        refs += [n.get("ref") for n in ann.get("hard_negatives", [])]
        refs += [c.get("evidence_reference") for c in ann.get("expected_structured_claims", []) if c.get("evidence_reference")]
        return refs

    # QC-08 every evidence reference resolves in dataset v1
    def qc08_evidence_resolves(self) -> None:
        for qid, ann in self.annotations.items():
            for ref in self._refs(ann):
                if not isinstance(ref, str) or not ct.EVIDENCE_PATTERN.match(ref):
                    self.add("QC-08", str(qid), f"malformed evidence reference {ref!r}")
                elif not self.kb.evidence_exists(ref):
                    self.add("QC-08", str(qid), f"evidence {ref} not found in dataset v1")

    # QC-09 required articles are current, unless the question is about revisions
    def qc09_article_versions(self) -> None:
        revision_intents = {"INT-06", "INT-07", "INT-08"}
        for qid, ann in self.annotations.items():
            if ann.get("intent_id") in revision_intents or set(ann.get("secondary_intent_ids", [])) & revision_intents:
                continue
            for group in ann.get("required_evidence", []):
                for ref in group:
                    doc = ref[4:].split("#")[0] if ref.startswith("doc:KA-") else None
                    if doc and doc in self.kb.records and not self.kb.is_current(doc):
                        self.add("QC-09", str(qid), f"required article {doc} is superseded by {self.kb.superseded_by(doc)}")

    # QC-10 hard negatives are real records and never also relevant
    def qc10_hard_negatives(self) -> None:
        for qid, ann in self.annotations.items():
            positive = {r for g in ann.get("required_evidence", []) for r in g} | set(ann.get("acceptable_evidence", []))
            pos_docs = {r.split(":", 1)[1].split("#")[0] for r in positive if r.startswith("doc:")}
            refs = [n.get("ref") for n in ann.get("hard_negatives", [])]
            if len(refs) != len(set(refs)):
                self.add("QC-10", str(qid), "hard negative listed twice")
            for neg in ann.get("hard_negatives", []):
                if neg.get("reason") not in ct.HARD_NEGATIVE_REASONS:
                    self.add("QC-10", str(qid), f"unknown hard negative reason {neg.get('reason')}")
                ref = neg.get("ref", "")
                if ref in positive or (ref.startswith("doc:") and ref[4:].split("#")[0] in pos_docs):
                    self.add("QC-10", str(qid), f"hard negative {ref} is also relevant evidence")

    # QC-11 claims are well formed and cite this question's evidence
    def qc11_claims(self) -> None:
        for qid, ann in self.annotations.items():
            claims = ann.get("expected_structured_claims", [])
            if not claims:
                self.add("QC-11", str(qid), "no expected claims")
            evidence = {r for g in ann.get("required_evidence", []) for r in g} | set(ann.get("acceptable_evidence", []))
            for claim in claims:
                if set(claim) != {"subject", "predicate", "object", "evidence_reference", "claim_type"}:
                    self.add("QC-11", str(qid), f"claim fields {sorted(claim)}")
                    continue
                if claim["predicate"] not in ct.PREDICATES:
                    self.add("QC-11", str(qid), f"unknown predicate {claim['predicate']}")
                if claim["claim_type"] not in ct.CLAIM_TYPES:
                    self.add("QC-11", str(qid), f"unknown claim_type {claim['claim_type']}")
                    continue
                ref = claim["evidence_reference"]
                if claim["claim_type"] in ct.CLAIMS_WITHOUT_EVIDENCE:
                    if ref is not None and ref not in evidence:
                        self.add("QC-11", str(qid), f"{claim['claim_type']} claim cites {ref} outside the question's evidence")
                elif ref is None or ref not in evidence:
                    self.add("QC-11", str(qid), f"{claim['claim_type']} claim needs evidence from the question's evidence, got {ref}")
                if claim["claim_type"] == "inferred_fact" and not str(ref).startswith("inf:"):
                    self.add("QC-11", str(qid), "inferred_fact claim must cite an inf: reference")
            negatives = [c for c in claims if c.get("claim_type") in ("closed_world_negative", "open_world_unknown")]
            if ann.get("answerability", "").startswith("unanswerable") and not negatives:
                self.add("QC-11", str(qid), "unanswerable question needs an absence claim")

    # QC-12 graded relevance agrees with the evidence lists
    def qc12_relevance(self) -> None:
        for qid, ann in self.annotations.items():
            rel = ann.get("relevance", {})
            for ref, grade in rel.items():
                if grade not in ct.RELEVANCE_GRADES:
                    self.add("QC-12", str(qid), f"grade {grade} for {ref}")
            for group in ann.get("required_evidence", []):
                for ref in group:
                    if rel.get(ref) != 3:
                        self.add("QC-12", str(qid), f"required {ref} must have grade 3")
            for ref in ann.get("acceptable_evidence", []):
                if rel.get(ref) not in (1, 2, 3):
                    self.add("QC-12", str(qid), f"acceptable {ref} needs grade 1 or 2")
            for neg in ann.get("hard_negatives", []):
                if rel.get(neg.get("ref")) != 0:
                    self.add("QC-12", str(qid), f"hard negative {neg.get('ref')} must have grade 0")

    # QC-13 scenario ids exist and agree with the cited articles
    def qc13_scenarios(self) -> None:
        from medgraph.corpus.needs import ARTICLE_SCENARIO

        for qid, q in self.questions.items():
            sc = q.get("scenario_id")
            if sc is None:
                continue
            if sc not in cat.SCENARIO_BY_CODE:
                self.add("QC-13", str(qid), f"unknown scenario {sc}")
                continue
            ann = self.annotations.get(qid, {})
            docs = {r[4:].split("#")[0] for g in ann.get("required_evidence", []) for r in g if r.startswith("doc:KA-")}
            series_sc = {ARTICLE_SCENARIO.get(self.kb.series(d)[0]) for d in docs if d in self.kb.records}
            if series_sc and sc not in series_sc:
                self.add("QC-13", str(qid), f"scenario {sc} does not match required articles {sorted(docs)}")

    # QC-14 system and component ids exist
    def qc14_entities(self) -> None:
        for qid, ann in self.annotations.items():
            for sid in ann.get("system_ids", []):
                if self.kb.table_of.get(sid) != "PRODUCT_SYSTEMS":
                    self.add("QC-14", str(qid), f"unknown system {sid}")
            for pid in ann.get("component_ids", []):
                if self.kb.table_of.get(pid) != "PARTS":
                    self.add("QC-14", str(qid), f"unknown component {pid}")

    # QC-15 a paraphrase group carries one answer key
    def qc15_paraphrase_consistency(self) -> None:
        groups: dict[str, set[str]] = defaultdict(set)
        group_of: dict[str, set[str]] = defaultdict(set)
        for qid, q in self.questions.items():
            ann = dict(self.annotations.get(qid, {}))
            for key in ("question_id", "difficulty", "annotation_provenance", "annotation_status"):
                ann.pop(key, None)
            groups[q["paraphrase_group_id"]].add(ct.canonical_json(ann))
            group_of[q["paraphrase_group_id"]].add(str(self.splits.get(qid, {}).get("leakage_group_id")))
        for pg, keys in groups.items():
            if len(keys) > 1:
                self.add("QC-15", pg, f"paraphrase group has {len(keys)} different answer keys")
            if len(group_of[pg]) > 1:
                self.add("QC-16", pg, f"paraphrase group spans leakage groups {sorted(group_of[pg])}")

    # QC-16 a leakage group stays on one side (paraphrase leakage)
    def qc16_leakage(self) -> None:
        sides: dict[str, set[str]] = defaultdict(set)
        for s in self.c["splits"]:
            split = s.get("split")
            if split not in ct.PARTITIONS:
                self.add("QC-23", str(s.get("question_id")), f"unknown split {split}")
                continue
            sides[s["leakage_group_id"]].add(ct.SIDE_OF_PARTITION[split])
        for group, found in sides.items():
            if len(found) > 1:
                self.add("QC-16", group, "leakage group appears on both the open and the test side")

    # QC-17 demand records carry deterministic synthetic session data, eval records none
    def qc17_demand(self) -> None:
        cfg = self.c["config"]["demand"]
        lo, hi = cfg["window_start"], cfg["window_end"]
        for qid, q in self.questions.items():
            split = self.splits.get(qid, {}).get("split")
            if split == "demand":
                if not ct.SESSION_ID.match(str(q.get("session_id"))):
                    self.add("QC-17", str(qid), "demand record needs a SESS-NNNNN session")
                at = q.get("asked_at")
                if not isinstance(at, str) or not (lo <= at <= hi):
                    self.add("QC-17", str(qid), f"asked_at {at} outside the configured window")
            elif q.get("session_id") is not None or q.get("asked_at") is not None:
                self.add("QC-17", str(qid), "evaluation records carry no session or timestamp")

    # QC-18 dataset compatibility
    def qc18_dataset(self) -> None:
        manifest = self.c["manifest"]
        identity = dataset_identity()
        bound = manifest.get("dataset", {})
        for key in ("dataset_id", "dataset_version", "seed", "content_fingerprint"):
            if bound.get(key) != identity[key]:
                self.add("QC-18", key, f"corpus bound to {bound.get(key)!r}, dataset is {identity[key]!r}")
        for qid, q in self.questions.items():
            if q.get("dataset_version") != identity["dataset_version"]:
                self.add("QC-18", str(qid), f"dataset_version {q.get('dataset_version')} is not {identity['dataset_version']}")
            if q.get("corpus_version") != manifest.get("corpus_version"):
                self.add("QC-18", str(qid), f"corpus_version {q.get('corpus_version')} is not {manifest.get('corpus_version')}")

    # QC-19 frozen fingerprints match the files
    def qc19_freeze(self) -> None:
        manifest = self.c["manifest"]
        recorded = manifest.get("fingerprints", {})
        actual = compute_fingerprints(self.c, self.c["config"], self.c["taxonomy"], dataset_identity())
        for partition in ct.FROZEN_PARTITIONS:
            if recorded.get("partitions", {}).get(partition) != actual["partitions"][partition]:
                self.add("QC-19", partition, "frozen partition changed since the manifest was written")
        for key in ("questions", "annotations", "splits", "taxonomy", "config", "benchmark"):
            if recorded.get(key) != actual[key]:
                self.add("QC-19", key, f"{key} fingerprint does not match the manifest")

    # QC-20 no near-duplicate of the same entities across the open and test sides
    def qc20_near_duplicates(self) -> None:
        threshold = self.c["config"]["near_duplicate_threshold"]
        rows = []
        for qid, q in self.questions.items():
            split = self.splits.get(qid, {}).get("split")
            if split not in ct.PARTITIONS:
                continue
            ann = self.annotations.get(qid, {})
            entities = frozenset(ID_IN_TEXT.findall(q["text"])) | frozenset(ann.get("component_ids", []))
            rows.append((qid, ct.SIDE_OF_PARTITION[split], trigrams(q["text"]), entities, self.splits[qid]["leakage_group_id"]))
        test = [r for r in rows if r[1] == "test"]
        open_ = [r for r in rows if r[1] == "open"]
        for a in test:
            for b in open_:
                if a[3] & b[3] and similarity(a[2], b[2]) >= threshold:
                    self.add("QC-20", a[0], f"near-duplicate of {b[0]} across sides ({a[4]} / {b[4]})")

    # QC-21 provenance values and review claims
    def qc21_provenance(self) -> None:
        reviewed = {r.get("question_id") for r in self.c.get("review_log", [])}
        for qid, ann in self.annotations.items():
            if ann.get("annotation_status") not in ct.ANNOTATION_STATUS:
                self.add("QC-21", str(qid), f"unknown annotation_status {ann.get('annotation_status')}")
            prov = ann.get("annotation_provenance", {})
            for part in ("answerability", "evidence", "claims", "hard_negatives"):
                if prov.get(part) not in ct.ANNOTATION_PROVENANCE:
                    self.add("QC-21", str(qid), f"provenance for {part}: {prov.get(part)}")
            claims_review = "human_reviewed" in prov.values() or ann.get("annotation_status") == "reviewed"
            if claims_review and qid not in reviewed:
                self.add("QC-21", str(qid), "marked reviewed but the review log has no entry")

    # QC-22 answer keys stay out of question records
    def qc22_separation(self) -> None:
        for qid, q in self.questions.items():
            leaked = ct.ANSWER_KEY_FIELDS & set(q) | ct.ANSWER_KEY_FIELDS & set(q.get("provenance", {}))
            if leaked:
                self.add("QC-22", str(qid), f"answer-key fields in question record: {sorted(leaked)}")

    # QC-23 split manifest values
    def qc23_split_manifest(self) -> None:
        version = self.c["manifest"].get("benchmark_version")
        for s in self.c["splits"]:
            if s.get("benchmark_version") != version:
                self.add("QC-23", str(s.get("question_id")), f"benchmark_version {s.get('benchmark_version')} is not {version}")
        counts = Counter(s.get("split") for s in self.c["splits"])
        for partition in ct.PARTITIONS:
            if counts.get(partition, 0) != self.c["manifest"].get("counts", {}).get("by_partition", {}).get(partition):
                self.add("QC-23", partition, "partition size differs from the manifest")

    # QC-24 all 24 seed questions are retained verbatim
    def qc24_seeds(self) -> None:
        from medgraph.corpus.needs import SEED_FILE

        seeds = {s["id"]: s["text"] for s in json.loads(SEED_FILE.read_text(encoding="utf-8"))["questions"]}
        kept = {q["provenance"].get("seed_id"): q for q in self.c["questions"] if q.get("provenance", {}).get("seed_id")}
        if len(seeds) != SEED_COUNT:
            self.add("QC-24", "seeds", f"expected {SEED_COUNT} seed questions, found {len(seeds)}")
        for sid, text in seeds.items():
            q = kept.get(sid)
            if q is None:
                self.add("QC-24", sid, "seed question missing from the corpus")
            elif q["generation_method"] == "seed_authored" and q["text"] != text:
                self.add("QC-24", sid, "seed text changed but generation_method says seed_authored")

    def run(self) -> list[Violation]:
        for name in sorted(n for n in dir(self) if re.match(r"qc\d\d_", n)):
            getattr(self, name)()
        return sorted(self.v, key=lambda x: (x.rule, x.subject, x.message))


def validate_corpus(corpus: dict[str, Any], kb: KB | None = None) -> list[Violation]:
    return Checker(corpus, kb or load_kb()).run()


RULES = {
    "QC-01": "record shape, field types and identifier formats",
    "QC-02": "question_id unique in every file",
    "QC-03": "no duplicate text across partitions or within an evaluation partition",
    "QC-04": "each question has exactly one annotation and one split row",
    "QC-05": "intents exist in the taxonomy",
    "QC-06": "answerability, behaviour, difficulty and reasoning type allowed and consistent",
    "QC-07": "required evidence present exactly when answerability needs it",
    "QC-08": "evidence references resolve in dataset v1 (documents, sections, records, facts, inferences)",
    "QC-09": "required articles are current unless the intent is about revisions",
    "QC-10": "hard negatives are real records and never also relevant",
    "QC-11": "claims well formed and cite the question's own evidence",
    "QC-12": "graded relevance agrees with the evidence lists",
    "QC-13": "scenario ids exist and match the cited articles",
    "QC-14": "system and component ids exist",
    "QC-15": "one answer key per paraphrase group",
    "QC-16": "paraphrase groups inside one leakage group; leakage groups on one side",
    "QC-17": "demand records have synthetic sessions and in-window timestamps; evaluation records have neither",
    "QC-18": "corpus bound to the dataset identity it is validated against",
    "QC-19": "frozen partitions and files match the manifest fingerprints",
    "QC-20": "no near-duplicate about the same entities across the open and test sides",
    "QC-21": "provenance values allowed; nothing marked reviewed without a review log entry",
    "QC-22": "question records hold no answer-key fields",
    "QC-23": "split rows carry the benchmark version; partition sizes match the manifest",
    "QC-24": "all 24 Mission 01 seed questions retained",
}
