# ADR 0007: Structured claims checked by a deterministic verifier, with a bounded document path

- Status: Accepted
- Recorded: 2026-12-23, Mission 04.
- Supersedes: point 3 of ADR 0002 (the ID-only grounding check as the agent's safeguard).

## Context

ADR 0002 made the agent withhold an answer that names an entity ID no tool
returned. Mission 00 showed that this check accepts six of eight crafted
unsupported answers (finding F-03): a reversed dependency, a wrong predicate,
an invented attribute, an answer with no IDs, an ID echoed by a not-found
result, and an invented count. Mission 04 reproduced the same result on
dataset v1 (docs/evaluation/verification/MISSION00_REGRESSION.md).

The check looks at strings, not statements. Any fix that keeps free prose as
the answer has to recover the statements from the prose first.

Constraints: the model is a local 7B model (qwen2.5:7b through Ollama); no new
model, framework or external model service; the read-only tool surface stays
as it is; dataset v1 and the frozen corpus do not change.

## Alternatives

| | A. Free text, post-hoc extraction | B. Structured claims, deterministic verifier | C. Hybrid |
| --- | --- | --- | --- |
| What the model returns | prose | a JSON answer plan of typed claims citing evidence IDs | claims for graph facts, prose for documents |
| Who finds the claims | a second component (rules or a model) | the model, explicitly | both |
| Checks | on extracted claims; missed statements pass | every claim, by type | deterministic for claims, "limited" NL checks for prose |
| What the user sees | the original prose | template text built from supported claims only | claims plus labelled prose |
| Main risk | extraction misses or misreads statements; unsupported prose survives | the schema cannot express some answers; a small model may not follow the format | status semantics of the prose part; string overlap mistaken for entailment |
| Needs a second model | likely | no | likely for NL checks |

## Decision

B, with a bounded document path.

1. The model's final message is an answer plan: `status` (answer, not_found,
   no_information, clarify, out_of_scope) and typed claims that cite evidence
   IDs (E1, E2, ...) from the tool results.
2. Every successful tool result is split into evidence items in a
   request-scoped ledger (`medgraph/verification/ledger.py`), bound to the
   dataset identity the source was verified against. Tool errors are recorded
   but never become evidence; a not-found result becomes an `absence` item
   that supports only a nonexistence claim.
3. A deterministic verifier (`verifier.py`) gives each claim one of eight
   statuses. Support needs evidence from this request that entails the claim
   and the verified dataset agreeing with that evidence. Rejection as
   `contradicted` needs a closed-world basis (a complete listing, a
   single-valued field, the entity index, an ontology domain or range).
4. The answer is rendered from supported claims only, by fixed templates
   (`render.py`). Withheld claims are returned with status and reason and are
   never part of the answer text.
5. Documents: a claim about document content is checked as an exact quotation
   of a named section. Paraphrase is `insufficient_evidence`, not support. A
   revision note can be quoted, with a fixed caveat; a claim that a revision
   made a change is `unsupported_claim_type` (F-15).
6. Repair: one format repair when the model answers in prose that names
   entities, counted inside the existing six-step budget. No repair after a
   claim is rejected: the verifier's verdict is final for that request.
7. The ID-only check stays, as the legacy `grounded` field and as the guard for
   prose drafts. It is documented as not a correctness flag.

## Trade-offs

- Answers read as templates, not natural prose. This is deliberate: there is no
  unchecked text in the answer.
- A 7B model must produce JSON in a fixed shape. The parser accepts aliases and
  one repair; claims it cannot read are reported as `verification_error`.
- Some correct answers are withheld: a true fact the agent did not retrieve is
  `insufficient_evidence`. The design prefers a refusal to an unchecked claim.
- Relevance is not checked. A supported claim may be true but not answer the
  question (observed in the live run).

## Guarantees (what the code establishes, for the implemented claim types)

- No text reaches `answer` unless it is a template rendering of a claim the
  verifier marked `supported`, a fixed refusal, or a clarification naming
  entities verified to exist.
- A supported claim is backed by evidence returned by a tool in the same
  request, from the dataset identity the API verified at startup, and agrees
  with that dataset.
- Inferred facts are supported only if their proof re-derives from asserted
  premises under R1, R2 or R3 with axioms present in the ontology.
- A claim citing evidence that does not exist, or evidence that does not
  support it, is rejected.
- A not-found result or a tool error never supports a positive claim.
- A complete list or exact count is never supported from a truncated listing
  without the reported total.

These hold for the nine implemented claim types and the current tool surface.
They do not make the agent truthful in general: they bound what can be shown
as verified.

## Known limitations

- The verifier checks claims, not whether they answer the question.
- Paraphrase, summaries, causal, temporal and advice claims are not checked:
  they are refused (`unsupported_claim_type`) or withheld.
- Label resolution only matches labels a tool returned in the request.
- Source drift after startup is not detected (existing risk).
- The benchmark cases were written by the verifier's author; the dev
  evaluation uses rule-derived answer keys from the same dataset.
- Prompt-injection coverage is a small regression suite, not a proof.

## Extension points

- New claim types: add the type to `IMPLEMENTED_CLAIM_TYPES`, a rule to
  `verifier.RULES` (a module assertion keeps the two equal) and a template in
  `render.py`.
- Document retrieval (Mission 05): new tools add new evidence types to the
  ledger; the exact-quotation rule applies unchanged.
- An entailment checker for paraphrase would add a new status path; it must not
  reuse `supported`.
