# Missions

MedGraph changes through numbered missions. Each mission has a specification
that is reviewed before work starts, acceptance tests, and a record of what
was actually done and verified.

| Mission | Title | Status |
| --- | --- | --- |
| [00](MISSION_00_BASELINE.md) | Engineering baseline and product evolution | Complete (documentation only) |
| [01](MISSION_01_DATA_INTEGRITY.md) | Scenario-driven synthetic data integrity | Implemented locally; Snowflake reloaded in Mission 02; not pushed |
| [02](MISSION_02_CANONICAL_KNOWLEDGE.md) | Canonical knowledge architecture and dataset reconciliation | Complete locally and live verified on Snowflake v1; not pushed |
| [03](MISSION_03_QUESTION_CORPUS.md) | Synthetic question corpus and frozen evaluation architecture | Complete locally; labels not human-reviewed; not pushed |
| [04](MISSION_04_CLAIM_VERIFICATION.md) | Claim-level verification, evidence integrity and reliable agent responses | Complete locally; measured on dev only; not pushed |
| [05A](MISSION_05A_RELIABILITY_RECOVERY.md) | Agent reliability recovery, question understanding, deterministic routing and knowledge retrieval | Implemented locally; recovered on dev by routing, model-assisted path incomplete; not pushed |
| [05](MISSION_05_RETRIEVAL_AND_COMPOSITION.md) | Comparative retrieval, graph-enhanced knowledge discovery and compositional query execution | Implemented locally; measured on dev only, graph-enhanced BM25 served, dense evaluated not served; not pushed |
| 06 to 11 | See [ROADMAP.md](../ROADMAP.md) | Planned |

## How a mission runs

1. **Specify.** Write `MISSION_NN_<NAME>.md`: goal, scope, findings
   addressed, design, validation rules, fixtures, regression protection,
   documentation updates, acceptance tests, risks.
2. **Review.** Open decisions in the roadmap are settled before code changes.
3. **Implement** in small Conventional Commits, each with passing gates.
4. **Verify** against the mission's acceptance tests and the shared criteria
   in [ACCEPTANCE_CRITERIA.md](../engineering/ACCEPTANCE_CRITERIA.md).
5. **Record.** Append a "Record" section to the mission file: what changed,
   exact verification results, changed test expectations and why, anything
   not verified. Update `PROJECT_STATE.md` and `ENGINEERING_STATE.md`.

Nothing is pushed or deployed as part of a mission without explicit approval.
