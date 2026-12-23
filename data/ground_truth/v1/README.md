# Ground truth v1

The answer key for the seed-42 dataset (dataset v1, scenario catalog v1). It
is synthetic and is not maintenance or clinical guidance.

| File | Contents |
| --- | --- |
| `expected_relationships.json` | The expected subject part, model, series, revision and predecessor of every article. The part each procedure applies to. The component each system-level symptom implicates. The responsible department per system type. Deliberate gaps. Positive and negative relationship examples. |
| `questions.json` | 24 seed questions. Each has a stable id, paraphrase family, scenario, intent, answerability label, evidence-case label, expected evidence (exact, acceptable, distractors) and expected answer. |

## Provenance: authored or derived

| Record | Kind | Notes |
| --- | --- | --- |
| Everything in both files | **Authored** | Written by hand from the scenario design. Not produced by running the generator or reading graph output. |
| Scenario catalog (`backend/src/medgraph/scenarios.py`) | **Authored** | Failure modes, article series, revision notes and the article plan. |
| Generated rows for seed 42 | **Derived** | Produced by `generate_dataset(42)` from the catalog. |
| Scenario subjects on other seeds | **Derived** | When a seed lacks an authored part, the generator substitutes another part of the same system. `python -m medgraph.manifest --seed N` lists the substitutions under `derived_substitutions`. Seed 42 has none. |

The validator (`python -m medgraph.validation --seed 42`) compares the
generated rows with these files. Rules G-01 to G-04 cover this file set. G-03
also checks that these files agree with the catalog. A disagreement fails
the check; it does not regenerate either side.

## Evidence cases

The `evidence_case` label separates the ways a question can fail to have a
supported answer:

| Case | Meaning | Example |
| --- | --- | --- |
| `no_document` | No article or procedure exists for the subject | Q-013, infusion pump occlusion alarms |
| `retrieval_sensitive` | A document exists, but it shares few words with the question | Q-008 |
| `distractor_prone` | A plausible but wrong article is likely to be retrieved | Q-005, Q-006, Q-007, Q-010 |
| `superseded_only` | The asked-about content appears only in a superseded revision | Q-003 |
| `ambiguous` | The wording matches several entities | Q-018, Q-019 |
| `out_of_domain` | Outside field service, or clinical advice | Q-020, Q-021 |
| `insufficient` | Related records exist but do not establish the answer | Q-015, Q-016 |
| `supported` | Current evidence exists | Q-001 |

"Retrieved but not supporting" is not a property of the data; it is an
outcome of a retrieval run. The `distractors` lists name the articles that
must not be accepted as support, so Mission 05 can measure it.

## Rules for changes

- Never edit v1 in place after it is used for an evaluation. Copy it to `v2/`.
- When the corpus is split (Mission 03), every question of one `family_id`
  goes to the same split.
