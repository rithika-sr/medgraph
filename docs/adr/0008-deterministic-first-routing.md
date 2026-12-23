# ADR 0008: Deterministic-first routing with a question specification, entity resolution and section retrieval

- Status: Accepted
- Recorded: 2026-12-23, Mission 05A.
- Builds on: ADR 0007 (claim verification, unchanged in what it accepts).

## Context

Mission 04 made every shown statement a verified claim, but the agent became
less useful: the live regression suite fell from 8 of 8 to 5 of 8 and 9 of 26
live dev questions behaved as expected. The root-cause matrix
([ROOT_CAUSES.md](../evaluation/reliability/ROOT_CAUSES.md)) shows the
verifier was not the cause. The earliest failures were:

- no entity resolution: the model turned names into invented IDs (SYS-084,
  INC-001) and nothing detected ambiguous references ("the battery");
- retrieval: `search_entities` matches labels only, so symptom wording never
  reaches article sections;
- the model writing claims, bases and citations for questions the graph can
  answer directly (direction, R3 basis, citations, a 15-claim plan that timed
  out);
- no check that the answer is about what was asked (F-17).

## Decision

1. **QuestionSpec.** Every question is first parsed into a typed
   specification: intent, mentions, resolved entities with a resolution
   status, requested predicate and direction, class, attribute, document
   section focus, answer shape and completeness requirement. Each field
   records where it came from (`parsed` from the wording, `resolved` against
   the dataset). The model never fills it, and a model-written ID never
   becomes a user reference.
2. **Entity resolution against the verified dataset.** Exact IDs, exact
   normalized labels, a bounded alias set derived from the data (system model
   codes and device-type phrases) plus a short documented synonym table, and
   whole-word part-name matches. Several candidates on different systems with
   no context is `ambiguous`; an unmatched model-style name ("CT Scanner Model
   CX-80") is `unresolved`. No fuzzy matching.
3. **Deterministic routes** for questions with a resolved entity and a
   supported intent: entity lookup, class membership, relationship (with
   direction), collection and count, document questions (section retrieval),
   clarification, name not found, out of scope. A route calls the same
   registered read-only tools as the model, registers the results in the same
   evidence ledger, builds claims citing the exact evidence items, and passes
   them through the unchanged verifier and renderer. There is no second,
   unverified response path.
4. **Model-assisted path** for everything else: the Mission 04 agent loop,
   given the resolved entities, with a new read-only `search_knowledge` tool.
5. **Section retrieval.** A BM25 index over article and procedure sections,
   built in memory from the rows the readiness check verified, bound to the
   dataset fingerprint. Results carry document ID, section, version status
   (current or superseded and by what), entity references and score. A score
   is never evidence; only the returned section text is.
6. **Relevance and completeness** are checked separately from factual
   support. Structured checks: subject entity, predicate, direction, class,
   attribute, document section, and, for model plans, that a not-found
   subject is an ID the user wrote. Supported claims that fail the check are
   withheld as not addressing the question.
7. **Citations.** Routes construct claims and citations together from the
   evidence they retrieved. For model plans, an optional citation repair
   replaces a citation only when the cited item exists, does not support the
   claim, and the claim is independently supported by exact evidence from the
   same request; the original citation and the repair are recorded. It is
   compared with the strict policy and off by default (see the evaluation).
8. **Fewer source reads.** The verifier's record cross-checks read the
   verified rows held by the readiness state instead of the source, and
   identical tool calls within one request are served once.
9. **Budget.** The 6-step limit is unchanged. A request deadline (55 s,
   inside the API's 60 s) stops new model calls when too little time remains.
   The worker thread is still not cancelled on an HTTP timeout (F-08).

New claim types, each with a deterministic rule: `name_not_found` (no entity
of the class has that label, closed world over labels), `non_membership`
(the complete type listing lacks the class) and `no_section` (no document for
an entity has the named section, closed world over the documents linked to
it).

## Alternatives

| Option | For | Against | Outcome |
|---|---|---|---|
| A. Prompt changes only | Cheap | Mission 04's one prompt change made the suite worse (4 of 8); does not fix retrieval or resolution | Rejected |
| B. Deterministic router before the existing agent | Removes model work where the graph knows the answer; keeps the agent for the rest | Router coverage is limited to wording it recognises | Chosen, with C's contract |
| C. Model writes a constrained query; code executes it | Handles varied wording | The 7B model already mis-picks directions; adds a model call | Not now; the QuestionSpec is the contract it would fill |
| D. A handler per intent only | Predictable | Rigid; no path for anything else | Partly: the routes are handlers, with B's fallback |
| Dense retrieval, reranker, vector store | Better recall on paraphrase | New model and dependency; 37 documents | Deferred to Mission 05 with measurements |

## Trade-offs

- Wording outside the router's patterns falls back to the model, which keeps
  its Mission 04 weaknesses.
- The synonym table is small and hand-written; it can miss domain terms and is
  a place where special-casing could creep in. It holds device-type synonyms
  only, and new entries need a reason in the code.
- Keeping verified rows in memory doubles the in-memory copy of a small
  dataset (about 330 rows). The rows are only replaced by a new verification.
- BM25 over short synthetic sections is lexical: "running hot" does not match
  "overheating".

## What it guarantees and what it does not

- Every shown statement is still a verified claim (ADR 0007).
- A routed answer is about the resolved entity, predicate and direction of
  the question by construction, and the relevance check confirms it.
- An ID the model invents cannot become the subject of a not-found answer.
- Relevance is structural: entities, predicates, directions, classes,
  sections. It does not establish that a quotation answers a "why" question in
  a semantic sense, only that it comes from the requested section of a
  document about the resolved entity.

## As built (Mission 05A)

Details that the decision above left open, and what changed while building:

- **Resolution rules added on dev failures.** After the first routed run on
  the dev split: three device-type synonyms (IV pump, bedside monitor,
  chemistry analyser), verb stopwords, a modifier rule (a part word whose
  preceding content word is not in that part's name, "gradient coil", is a
  part the dataset does not have and is reported unresolved), a head rule
  (the modifier rule applies only to the last word of a phrase, so in "ECG
  leads off" the word ECG still resolves to the ECG input board), and out-of-system part words (a word that matches parts only
  on another system than the one named) become an unresolved part, never the
  other system's part. These were tuned on dev; dev scores overstate
  generalisation. The first-pass results are kept
  (`docs/evaluation/reliability/component_results_first_pass.json`).
- **Document routes.** Retrieval leads to a part only through a Symptom or
  Purpose section with at least two matched terms. For an unresolved part
  phrase, a symptom match counts only if the matched part's name contains the
  phrase's head word ("incubator heater" is never answered from the reagent
  pump article). Current revisions are quoted first; an older revision is
  quoted only for a section the current ones lack, together with the
  supersession facts.
- **Version routes** list the part's articles, state for each current
  revision that nothing supersedes it and what it supersedes, and quote a
  matched "still/interim/limit" passage plus later revision notes (F-15: a
  note is not article content and the answer says so once).
- **Two-hop questions** ("articles about the parts of SYS-007") are not
  routed. They go to the model-assisted path rather than getting a one-hop
  answer about the wrong thing.
- **Relevance** sorts each supported claim into core, supporting or
  off_question. For a version question, supersession facts are core.
- **Citation repair** is implemented as an opt-in policy
  (`citation_policy="repair"`) and is off by default; the comparison is in
  `docs/evaluation/reliability/REPORT.md`.

## Extension points

- New intents: a pattern in `understanding/spec.py` and a route in
  `agent/router.py`.
- New aliases: `understanding/resolve.py`, with a reason.
- Retrieval: `understanding/retrieval.py` behind the `search_knowledge` tool;
  Mission 05 compares dense and hybrid options against this baseline.
