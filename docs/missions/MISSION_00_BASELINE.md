# Mission 00: Engineering baseline and product evolution

- **Status:** Complete. Documentation and evidence only; no application code
  changed.
- **Date:** 2026-12-23
- **Baseline commit:** `d7634b9` on `main`, clean and in sync with
  `origin/main`.

## Objective

Establish a verified baseline and a mission-based process before expanding
MedGraph. Investigate seven known findings against the repository, without
fixing them.

## What was done

1. Inspected the backend, frontend, ontology, reasoner, generator, Snowflake
   integration, agent and tools, deployment configuration, CI, docs and ADRs.
2. Ran every applicable verification command. Results are in
   [PROJECT_STATE.md](../PROJECT_STATE.md#verification-results-mission-00-2026-12-23).
3. Wrote four evidence scripts in
   [docs/evaluation/baseline/](../evaluation/baseline) and recorded their
   output as findings F-01 to F-13 in
   [ENGINEERING_STATE.md](../engineering/ENGINEERING_STATE.md).
4. Wrote the [roadmap](../ROADMAP.md), the shared
   [acceptance criteria](../engineering/ACCEPTANCE_CRITERIA.md), the
   [hosted live agent requirements](../security/HOSTED_LIVE_AGENT.md), the
   [reasoner profile](../evaluation/REASONER_PROFILE.md), and the
   [Mission 01 specification](MISSION_01_DATA_INTEGRITY.md).

## Outcome of the seven findings

| Brief item | Result | Finding |
| --- | --- | --- |
| 1. `DOCUMENTS` unrelated to article subject | Reproduced and refined: 39 of 40 miss the subject, 38 of 40 cross systems; also found the same defect in `SUPERSEDES` | F-01, F-02 |
| 2. Graph from seed, entities from Snowflake | Confirmed; the two agree today (identical fingerprints) but nothing detects drift | F-07 |
| 3. ID-only grounding | Confirmed with 6 accepted unsupported answers, including one about a nonexistent system | F-03 |
| 4. Reasoner profile | Documented; one pass reaches the fixpoint for the current ontology, 62% of inferences are type closure | F-12 |
| 5. Hosted live agent | Requirements written; timeout does not stop the worker; no logging | F-08, F-09, F-11 |
| 6. Quality gates | No frontend, browser, accessibility or contract tests; no dependency scanning in CI | F-10 |
| 7. Misleading content | Generic, topic-independent bodies; mismatched incident symptoms; no per-record synthetic notice | F-05, F-06 |

## Documentation corrections made

These were inaccuracies in existing docs, corrected because they described
the code wrongly. No behaviour changed.

- `SYSTEM_DESIGN.md`, ADR 0001 and the README said rules "do not feed each
  other" with an example that has no effect on the current ontology. They now
  state that one pass reaches the fixpoint today and when it would not.
- ADR 0001 said the reasoner was "fully tested"; it now says "covered by".
- `docs/engineering/SECURITY.md` moved to `docs/security/SECURITY.md`; links
  updated.

## Not verified

- The live LLM test suite: Ollama was not running.
- The Docker image.
- Python dependency vulnerabilities (no audit tool installed).

## Decisions waiting for review

R-1 to R-7 in [ROADMAP.md](../ROADMAP.md#decisions-requiring-review).
Mission 01 cannot start until R-1, R-2 and R-3 are settled.
