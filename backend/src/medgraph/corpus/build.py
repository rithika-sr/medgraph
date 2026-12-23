"""Build the question corpus files from dataset v1, deterministically.

The same inputs (dataset v1, config.json, taxonomy.json, the lexicon and the
seed questions) always give byte-identical files. No model is called and the
clock is never read: timestamps come from the window in config.json.
"""

from __future__ import annotations

import hashlib
import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from medgraph.corpus import contract as ct
from medgraph.corpus.kb import KB, dataset_identity, load_kb
from medgraph.corpus.needs import Need, derive_needs


def trigrams(text: str) -> set[str]:
    norm = f" {ct.normalize_text(text)} "
    return {norm[i : i + 3] for i in range(len(norm) - 2)}


def similarity(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a or b else 1.0


def stable_rank(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def load_config(directory: Path = ct.CORPUS_DIR) -> dict[str, Any]:
    return json.loads((directory / ct.CONFIG_FILE).read_text(encoding="utf-8"))


# ----------------------------------------------------------------- variants
def select_variants(
    need: Need, limit: int, max_similarity: float, used: set[str], frame_use: dict[str, int], frame_penalty: float
) -> list[dict[str, Any]]:
    """Seeds first, then the most dissimilar candidates (greedy max-min).

    Ties and near-ties go to frames used less often so far, which spreads
    frames across needs instead of repeating one pattern with new identifiers.
    """
    pool: list[dict[str, Any]] = []
    seen: set[str] = set()
    for seed_id, text in need.seeds:
        key = ct.normalize_text(text)
        if key not in seen:
            seen.add(key)
            pool.append({"text": text, "method": "seed_authored", "generic": False, "seed_id": seed_id, "frame_id": None})
    ordered = sorted(need.candidates, key=lambda c: stable_rank(need.need_id, c[0]))
    for text, method, generic, frame_id in ordered:
        key = ct.normalize_text(text)
        if key in seen or key in used:
            continue
        seen.add(key)
        pool.append({"text": text, "method": method, "generic": generic, "seed_id": None, "frame_id": frame_id})
    grams = [trigrams(item["text"]) for item in pool]

    def penalty(i: int) -> float:
        frame = pool[i]["frame_id"]
        return frame_penalty * frame_use.get(frame, 0) if frame else 0.0

    chosen = [i for i, item in enumerate(pool) if item["seed_id"]]
    if not chosen and pool:
        chosen = [min(range(len(pool)), key=lambda i: (penalty(i), i))]
    while len(chosen) < limit:
        best, best_key, best_raw = None, None, 2.0
        for i in range(len(pool)):
            if i in chosen:
                continue
            raw = max(similarity(grams[i], grams[j]) for j in chosen)
            key = (raw + penalty(i), i)
            if best_key is None or key < best_key:
                best, best_key, best_raw = i, key, raw
        if best is None or best_raw > max_similarity:
            break
        chosen.append(best)
    picked = [pool[i] for i in chosen]
    for item in picked:
        used.add(ct.normalize_text(item["text"]))
        if item["frame_id"]:
            frame_use[item["frame_id"]] = frame_use.get(item["frame_id"], 0) + 1
    return picked


# ------------------------------------------------------------------- splits
def assign_sides(needs: list[Need], config: dict[str, Any]) -> dict[str, str]:
    """Leakage group to side. Stratified by group kind, ordered by a salted hash."""
    split = config["split"]
    pinned = set(split["pinned_open_groups"])
    strata: dict[str, set[str]] = {}
    for need in needs:
        if need.leakage_group not in pinned:
            strata.setdefault(need.stratum, set()).add(need.leakage_group)
    side: dict[str, str] = {group: "open" for group in pinned}
    for stratum in sorted(strata):
        groups = sorted(strata[stratum], key=lambda g: stable_rank(split["salt"], g))
        for index, group in enumerate(groups):
            side[group] = "test" if index % split["test_every"] == split["test_offset"] else "open"
    return side


# ------------------------------------------------------------------- demand
def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def demand_sample(
    open_needs: list[Need], demand_texts: dict[str, list[dict[str, Any]]], kb: KB, config: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[str]]:
    cfg = config["demand"]
    rng = random.Random(config["random_seed"])
    start, end = _parse(cfg["window_start"]), _parse(cfg["window_end"])
    emerging_after = _parse(cfg["emerging_after"])
    span = int((end - start).total_seconds())
    pool = [n for n in open_needs if demand_texts.get(n.need_id)]
    ranked = sorted(pool, key=lambda n: stable_rank(config["split"]["salt"], "demand", n.need_id))
    # Emerging: groups whose first recorded incident falls after the cut-off.
    first_incident: dict[str, datetime] = {}
    for incident in kb.dataset["INCIDENTS"]:
        target = incident["affects_equipment_id"]
        group = f"LG-{target}"
        created = incident["created_at"] if isinstance(incident["created_at"], datetime) else _parse(str(incident["created_at"]))
        first_incident[group] = min(first_incident.get(group, created), created)
    emerging = {n.need_id for n in pool if n.leakage_group in first_incident and first_incident[n.leakage_group] >= emerging_after}
    base = {}
    for rank, need in enumerate(ranked):
        weight = 1.0 / ((rank + 1) ** cfg["zipf_exponent"])
        if need.answerability in ("unanswerable_knowledge_gap", "partially_answerable"):
            weight *= cfg["gap_weight"]
        base[need.need_id] = weight
    by_group: dict[str, list[Need]] = {}
    for need in pool:
        by_group.setdefault(need.leakage_group, []).append(need)
    counters: dict[str, int] = {}
    events: list[dict[str, Any]] = []
    session = 0

    def pick(when: datetime) -> Need:
        eligible = []
        for need in ranked:
            weight = base[need.need_id]
            if need.need_id in emerging:
                if when < emerging_after:
                    continue
                weight *= cfg["emerging_weight"]
            eligible.append((need, weight))
        total = sum(w for _, w in eligible)
        target = rng.random() * total
        for need, weight in eligible:
            target -= weight
            if target <= 0:
                return need
        return eligible[-1][0]

    def text_for(need: Need) -> dict[str, Any]:
        options = demand_texts[need.need_id]
        index = counters.get(need.need_id, 0)
        counters[need.need_id] = index + 1
        return options[index % len(options)]

    while len(events) < cfg["events"]:
        session += 1
        when = start + timedelta(seconds=rng.randrange(span))
        size = rng.choice(cfg["session_sizes"])
        need = pick(when)
        for step in range(size):
            if len(events) >= cfg["events"]:
                break
            if step:
                when += timedelta(seconds=rng.randrange(60, 900))
                siblings = by_group[need.leakage_group]
                need = siblings[rng.randrange(len(siblings))]
                if need.need_id in emerging and when < emerging_after:
                    continue
            events.append({"need": need, "variant": text_for(need), "session_id": f"SESS-{session:05d}", "asked_at": when.isoformat(timespec="seconds")})
    return events, sorted(emerging)


# ------------------------------------------------------------------ records
DIFFICULTY_UP = {"easy": "medium", "medium": "hard", "hard": "hard"}


def relevance_for(need: Need) -> dict[str, int]:
    grades: dict[str, int] = {}
    for ref in need.acceptable:
        grades[ref] = 1 if ref.startswith("rec:") else 2
    for group in need.required:
        for ref in group:
            grades[ref] = 3
    for negative in need.hard_negatives:
        grades.setdefault(negative["ref"], 0)
    return dict(sorted(grades.items()))


def annotation_for(question_id: str, need: Need, variant: dict[str, Any]) -> dict[str, Any]:
    difficulty = DIFFICULTY_UP[need.difficulty] if variant["generic"] else need.difficulty
    provenance = dict(need.provenance)
    if variant["seed_id"]:
        provenance["seed_id"] = variant["seed_id"]
    return {
        "question_id": question_id,
        "intent_id": need.intent_id,
        "secondary_intent_ids": list(need.secondary),
        "system_ids": list(need.system_ids),
        "component_ids": list(need.component_ids),
        "difficulty": difficulty,
        "reasoning_type": need.reasoning,
        "answerability": need.answerability,
        "required_evidence": [list(g) for g in need.required],
        "acceptable_evidence": list(need.acceptable),
        "hard_negatives": [dict(n) for n in need.hard_negatives],
        "relevance": relevance_for(need),
        "expected_structured_claims": [dict(c) for c in need.claims],
        "expected_response_behavior": need.behavior,
        "reference_answer": need.reference_answer,
        "annotation_status": "awaiting_review",
        "annotation_provenance": provenance,
    }


def question_for(question_id: str, need: Need, variant: dict[str, Any], session: str | None, asked_at: str | None, config: dict[str, Any]) -> dict[str, Any]:
    method = variant["method"]
    return {
        "question_id": question_id,
        "text": variant["text"],
        "scenario_id": need.scenario_id,
        "paraphrase_group_id": need.need_id,
        "session_id": session,
        "asked_at": asked_at,
        "dataset_version": config["dataset_version"],
        "corpus_version": config["corpus_version"],
        "generation_method": method,
        "provenance": {
            "generator": "medgraph.corpus.build",
            "need_kind": need.kind,
            "seed_id": variant["seed_id"],
            "frame_id": variant["frame_id"],
            "model_calls": 0,
        },
    }


# ----------------------------------------------------------------- manifest
def partition_fingerprints(corpus: dict[str, Any]) -> dict[str, str]:
    annotations = {a["question_id"]: a for a in corpus["annotations"]}
    splits = {s["question_id"]: s for s in corpus["splits"]}
    out = {}
    for partition in ct.PARTITIONS:
        rows = [
            {"question": q, "annotation": annotations.get(q["question_id"]), "split": splits.get(q["question_id"])}
            for q in sorted(corpus["questions"], key=lambda q: q["question_id"])
            if splits.get(q["question_id"], {}).get("split") == partition
        ]
        out[partition] = ct.sha256(rows)
    return out


def compute_fingerprints(corpus: dict[str, Any], config: dict[str, Any], taxonomy: dict[str, Any], identity: dict[str, Any]) -> dict[str, Any]:
    parts = partition_fingerprints(corpus)
    benchmark = {
        "benchmark_version": config["benchmark_version"],
        "corpus_version": config["corpus_version"],
        "protocol_version": ct.PROTOCOL_VERSION,
        "taxonomy": ct.sha256(taxonomy),
        "dataset": {k: identity[k] for k in ("dataset_id", "dataset_version", "seed", "content_fingerprint")},
        "partitions": {p: parts[p] for p in ct.FROZEN_PARTITIONS},
    }
    return {
        "questions": ct.sha256(sorted(corpus["questions"], key=lambda r: r["question_id"])),
        "annotations": ct.sha256(sorted(corpus["annotations"], key=lambda r: r["question_id"])),
        "splits": ct.sha256(sorted(corpus["splits"], key=lambda r: r["question_id"])),
        "taxonomy": ct.sha256(taxonomy),
        "config": ct.sha256(config),
        "partitions": parts,
        "benchmark": ct.sha256(benchmark),
    }


def build_manifest(corpus: dict[str, Any], config: dict[str, Any], taxonomy: dict[str, Any], emerging: list[str]) -> dict[str, Any]:
    identity = dataset_identity()
    counts = {p: sum(1 for s in corpus["splits"] if s["split"] == p) for p in ct.PARTITIONS}
    groups = {
        side: len({s["leakage_group_id"] for s in corpus["splits"] if ct.SIDE_OF_PARTITION[s["split"]] == side}) for side in ct.SIDES
    }
    return {
        "corpus_version": config["corpus_version"],
        "benchmark_version": config["benchmark_version"],
        "protocol_version": ct.PROTOCOL_VERSION,
        "taxonomy_version": taxonomy["taxonomy_version"],
        "canonicalization": ct.CANONICALIZATION,
        "dataset": identity,
        "frozen_partitions": list(ct.FROZEN_PARTITIONS),
        "counts": {
            "questions": len(corpus["questions"]),
            "by_partition": counts,
            "unique_texts": len({ct.normalize_text(q["text"]) for q in corpus["questions"]}),
            "paraphrase_groups": len({q["paraphrase_group_id"] for q in corpus["questions"]}),
            "leakage_groups_by_side": groups,
            "seed_questions": sum(1 for q in corpus["questions"] if q["provenance"]["seed_id"]),
        },
        "emerging_paraphrase_groups": emerging,
        "generation": {"generator": "medgraph.corpus.build", "model_calls": 0, "clock_reads": 0},
        "fingerprints": compute_fingerprints(corpus, config, taxonomy, identity),
    }


# ------------------------------------------------------------ review packet
def review_packet(corpus: dict[str, Any], size: int) -> list[dict[str, Any]]:
    annotations = {a["question_id"]: a for a in corpus["annotations"]}
    splits = {s["question_id"]: s["split"] for s in corpus["splits"]}
    cells: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for question in corpus["questions"]:
        if splits[question["question_id"]] == "demand":
            continue
        ann = annotations[question["question_id"]]
        cells.setdefault((ann["intent_id"], ann["answerability"]), []).append(question)
    packet = []
    round_index = 0
    while len(packet) < size and any(len(v) > round_index for v in cells.values()):
        for key in sorted(cells):
            members = sorted(cells[key], key=lambda q: stable_rank("review", q["question_id"]))
            if round_index < len(members) and len(packet) < size:
                q = members[round_index]
                ann = annotations[q["question_id"]]
                packet.append(
                    {
                        "question_id": q["question_id"],
                        "split": splits[q["question_id"]],
                        "text": q["text"],
                        "intent_id": ann["intent_id"],
                        "answerability": ann["answerability"],
                        "expected_response_behavior": ann["expected_response_behavior"],
                        "required_evidence": ann["required_evidence"],
                        "hard_negatives": [n["ref"] for n in ann["hard_negatives"]],
                        "reference_answer": ann["reference_answer"],
                        "reviewer_verdict": None,
                        "reviewer_notes": None,
                    }
                )
        round_index += 1
    return sorted(packet, key=lambda r: r["question_id"])


# -------------------------------------------------------------------- build
def build_corpus(directory: Path = ct.CORPUS_DIR) -> dict[str, Any]:
    """Everything the build writes, as Python values (nothing written)."""
    config = load_config(directory)
    taxonomy = json.loads((directory / ct.TAXONOMY_FILE).read_text(encoding="utf-8"))
    kb = load_kb()
    needs, audit = derive_needs(kb)
    sides = assign_sides(needs, config)
    variants_cfg = config["variants"]
    used: set[str] = set()
    frame_use: dict[str, int] = {}
    eval_rows: list[tuple[str, Need, dict[str, Any]]] = []
    demand_texts: dict[str, list[dict[str, Any]]] = {}
    for need in needs:
        test = sides[need.leakage_group] == "test"
        limit = variants_cfg["evaluation_per_need"] if test else variants_cfg["max_per_need"]
        chosen = select_variants(
            need, limit, variants_cfg["within_need_max_similarity"], used, frame_use, variants_cfg["frame_reuse_penalty"]
        )
        if test:
            partition = "challenge" if need.challenge else "heldout"
            eval_rows += [(partition, need, v) for v in chosen]
        else:
            keep = max(variants_cfg["dev_per_need"], sum(1 for v in chosen if v["seed_id"]))
            eval_rows += [("dev", need, v) for v in chosen[:keep]]
            if chosen[keep:]:
                demand_texts[need.need_id] = chosen[keep:]
    open_needs = [n for n in needs if sides[n.leakage_group] == "open"]
    events, emerging = demand_sample(open_needs, demand_texts, kb, config)

    order = {p: i for i, p in enumerate(ct.PARTITIONS)}
    eval_rows.sort(key=lambda r: (order[r[0]], r[1].need_id))
    questions, annotations, splits = [], [], []
    counter = 0
    for partition, need, variant in eval_rows:
        counter += 1
        qid = f"QC-{counter:05d}"
        questions.append(question_for(qid, need, variant, None, None, config))
        annotations.append(annotation_for(qid, need, variant))
        splits.append({"question_id": qid, "leakage_group_id": need.leakage_group, "split": partition, "benchmark_version": config["benchmark_version"]})
    for event in sorted(events, key=lambda e: (e["asked_at"], e["session_id"])):
        counter += 1
        qid = f"QC-{counter:05d}"
        need = event["need"]
        questions.append(question_for(qid, need, event["variant"], event["session_id"], event["asked_at"], config))
        annotations.append(annotation_for(qid, need, event["variant"]))
        splits.append({"question_id": qid, "leakage_group_id": need.leakage_group, "split": "demand", "benchmark_version": config["benchmark_version"]})
    corpus = {"questions": questions, "annotations": annotations, "splits": splits}
    manifest = build_manifest(corpus, config, taxonomy, emerging)
    packet = review_packet(corpus, config["review_packet_size"])
    return {**corpus, "manifest": manifest, "review_packet": packet, "seed_audit": audit, "config": config, "taxonomy": taxonomy}


OUTPUTS = {
    "questions": ct.QUESTIONS_FILE,
    "annotations": ct.ANNOTATIONS_FILE,
    "splits": ct.SPLITS_FILE,
    "review_packet": ct.REVIEW_FILE,
}


def render(built: dict[str, Any]) -> dict[str, str]:
    """File path (relative) to exact file content."""
    files = {}
    for key, name in OUTPUTS.items():
        files[name] = "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in built[key])
    files[ct.MANIFEST_FILE] = json.dumps(built["manifest"], indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    files["seed_audit.json"] = json.dumps(built["seed_audit"], indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    return files


def write_corpus(directory: Path = ct.CORPUS_DIR) -> dict[str, Any]:
    built = build_corpus(directory)
    for name, content in render(built).items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return built


def reproduction_differences(directory: Path = ct.CORPUS_DIR) -> list[str]:
    """Files whose content differs from a fresh build."""
    built = build_corpus(directory)
    diffs = []
    for name, content in render(built).items():
        path = directory / name
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            diffs.append(name)
    return diffs
