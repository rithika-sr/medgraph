# Claim-level verification

Mission 04, extended in Mission 05A. How an agent answer is turned into
claims, checked against evidence from the same request, checked for
relevance, and rendered. Decisions and alternatives:
[`ADR 0007`](../adr/0007-claim-level-verification.md) and
[`ADR 0008`](../adr/0008-deterministic-first-routing.md). Failure modes:
[`AGENT_THREAT_MODEL.md`](../security/AGENT_THREAT_MODEL.md).

Code: `backend/src/medgraph/verification/`.

![Verification flow](diagrams/09-claim-verification.svg)

![Deterministic-first routing](diagrams/10-routing.svg)

## Flow

0. **Understanding and routing** (Mission 05A, `understanding/` and
   `agent/router.py`). The question is read into a QuestionSpec and its
   references are resolved against the verified dataset. A question a fixed
   route reads is answered by that route: it calls the same tools, builds the
   claims with their citations, and continues at step 2. Otherwise the model
   loop runs. There is no other answer path.
1. **Tool calls.** The model loop: up to `MAX_STEPS = 6` model calls, six
   read-only tools (Mission 05A added `search_knowledge`), `MAX_ITEMS = 40`
   per listing. Every tool call gets an ID: `call-N` for the model,
   `route-N` for a route. Identical calls within one request run once.
2. **Evidence ledger** (`ledger.py`). Each tool result is turned into typed
   evidence items with request-scoped IDs (`E1`, `E2`, ...), bound to the
   dataset version and fingerprint. The model sees the IDs and a one-line
   summary of each item next to the raw tool result. Tool errors are recorded
   as errors, never as evidence.
3. **Answer plan** (`plan.py`). The model's final message is a JSON plan: a
   `kind` (answer, not_found, clarify, out_of_scope, insufficient) and a list
   of claims, each citing evidence IDs. Prose is not accepted as an answer; a
   message that is not a plan gets one repair request inside the step budget.
4. **Verifier** (`verifier.py`). Each claim is checked by a deterministic rule
   against the ledger and against a trusted view of the dataset
   (`trusted.py`). No model is involved.
5. **Relevance and completeness** (`understanding/relevance.py`). Each
   supported claim is judged core, supporting or off_question against the
   QuestionSpec. Off-question claims are not rendered.
6. **Rendering** (`render.py`). Supported claims are rendered by fixed
   templates. Everything else is withheld and listed with its status and
   reason. The model's own text is never shown as the answer.

## Contracts

All in `contracts.py`. Pydantic models; `Claim` and `Citation` forbid extra
fields.

**Claim**: `claim_id`, `claim_type`, `subject`, `predicate`, `object`,
`basis` (stated, inferred, any), `direction` (outgoing, incoming), `scope`
(subset, complete, exact, at_least), `evidence_refs`, `dataset_identity`.

Implemented claim types: existence, nonexistence, classification, attribute,
relationship, no_relationship, collection, count, quotation, and (Mission
05A) name_not_found, non_membership, no_section.

Known but unsupported (always withheld, status `unsupported_claim_type`):
paraphrase, causal, document_change, recommendation, temporal.

**Evidence**: `evidence_id`, `evidence_type` (fact, listing, entity_record,
entity_mention, document_section, absence, and in Mission 05A
document_outline and no_match), `source_entity`, `content`,
`dataset_version`, `dataset_fingerprint`, `fingerprint` (sha256 of the
content), `tool_call_id`, `tool`, `location`, `provenance` (always
`tool_result`). Evidence is frozen once registered.

A listing records `items`, `total`, `truncated` and `complete`. A listing is
complete only when it was not truncated.

**ClaimResult**: the claim, `status`, `reason`, `evidence_used`,
`evidence_provenance` (cited, resolved_by_verifier, none), `world` (closed,
open), `proof` (for inferred facts), `rendered` (template text, set only when
supported).

**AgentResponse** (the `/agent` contract, `agent-response/3`):
`response_status`, `answer`, `claims`, `citations`, `verification_summary`,
`limitations`, `dataset_identity`, `trace`, `steps`, `grounded`, and in
Mission 05A `route`, `question`, `relevance`, `completeness`, `execution`.
Shape and example: [API.md](../engineering/API.md).

`grounded` keeps its Mission 00 meaning: every ID in the answer text was
returned by a tool. It is not a verification result and the web page no
longer shows it as a badge.

## Claim statuses

| Status | Meaning |
|---|---|
| `supported` | Evidence from this request entails the claim and the dataset agrees |
| `contradicted` | Retrieved evidence and the dataset show the claim is false |
| `insufficient_evidence` | Not shown either way by what was retrieved; not necessarily false |
| `invalid_reference` | Cites evidence that does not exist or does not support it, or names no known entity |
| `ambiguous` | A reference matches more than one entity |
| `stale_evidence` | Claim or evidence bound to another dataset identity |
| `unsupported_claim_type` | The type cannot be checked deterministically |
| `verification_error` | The check failed, or the evidence disagrees with the dataset; never support |

Only `supported` claims are shown as facts.

## Closed world and open world

The dataset is complete for some questions and silent on others. The
verifier says which one it relied on (`world` on each result).

- **Closed world over IDs.** An ID that a lookup reports as not found does not
  exist in dataset v1. `nonexistence` is supported only by such a lookup.
- **Closed world over facts, per listing.** A complete (untruncated) listing of
  `S predicate ?` is the full set of those facts in the dataset, stated and
  inferred. It can contradict a claim or support `no_relationship` and a
  `complete` collection.
- **Open world otherwise.** A truncated listing, an empty attribute, a missing
  document section or a fact that was never retrieved gives
  `insufficient_evidence`, not `contradicted`. "Not documented" means not in
  this dataset, not that the thing is false in the world.

## Verification rules

| Claim type | Supported when | Contradicted when |
|---|---|---|
| existence | a record, mention or fact for the ID is in the ledger | a not-found result for the ID |
| nonexistence | a not-found result for the ID, and the dataset agrees | the entity is in the ledger or the dataset |
| classification | a type fact, or a record or mention whose class is a subclass of the claimed class (R3) | a complete `rdf:type` listing without the class |
| attribute | the record field equals the value after normalisation, and the dataset agrees | the field holds a different value |
| relationship | a fact (or its R2 inverse) in the ledger; the predicate is in the ontology; basis matches; inferred facts have a proof that re-derives | domain or range violation, basis mismatch, or a complete listing without the fact |
| no_relationship | a complete, empty listing for the subject, predicate and direction | a listing with items |
| collection | subset: every item is in a listing. complete: a complete listing equals the set | an item missing from a complete listing, or a complete claim over a different set |
| count | the reported total matches (exact) or is at least the value (at_least) | the reported total differs |
| quotation | the text appears in the named section of the document, whitespace-normalised, and the document body in the dataset agrees | the section exists and does not contain the text |
| name_not_found | a search over entity names and titles in this request found nothing for a part of the name (for "CT Scanner Model CX-80", the code "CX-80"), and no label in the dataset contains it | a label equals the name |
| non_membership | a complete `rdf:type` listing of the entity lacks the class, or its record's class is not a subclass of it | the dataset types the entity as the class |
| no_section | complete incoming `documents` and `appliesTo` listings for the entity, and an outline of every listed document, none with the section | a listed document has the section |

Checks common to every claim, in order:

1. The claim parses (`malformed` otherwise, giving `verification_error`).
2. The claim type is implemented.
3. The claim's dataset identity matches the running dataset.
4. Every cited evidence ID exists, belongs to this dataset, and is not an
   absence cited for a positive claim.
5. The rule runs. An exception inside a rule is `verification_error`.
6. A cited item must be one the rule used, a listing that holds the fact the
   rule used (same tool call, predicate and direction, the other end among its
   items), or the entity record from the same tool call and entity. Otherwise
   the citation does not support the claim (`invalid_reference`), even if
   other evidence would.

When a claim cites nothing, the verifier may use matching evidence from the
ledger and records `evidence_provenance: resolved_by_verifier`. It never uses
facts that no tool returned in this request.

### Proofs

Inferred facts carry `{rule, from, axioms}`. `TrustedView.check_proof`
re-derives them: R1 (transitive `dependsOn` and `supersedes`) over a chain of
two or more asserted premises, R2 (inverse pairs) over one asserted premise,
R3 (subclass) over an asserted type and the ontology's subclass axioms. The
rule must be in the reasoner profile. A proof that does not re-derive is
`verification_error`.

### Documents and F-15

Document claims are exact quotations only. Paraphrase cannot be checked
deterministically and is withheld. A quotation from a `Revision note`
section is supported as a quotation but rendered with this caveat: the note
says what changed; it is not proof that the article text changed. A claim
that an article changed (`document_change`) is unsupported. The data is not
corrected (finding F-15).

## Response policies

`render.respond` maps the plan and the claim results to one response status.

| Case | Response status | Answer |
|---|---|---|
| Plan could not be parsed after one repair | `verification_failed` | "I don't know." with the reason |
| Plan `not_found`, nonexistence supported | `not_found` | "I don't know. X was not found in the dataset." |
| Plan `clarify`, two or more options verified to exist | `clarification_needed` | the options, by label and ID |
| Plan `out_of_scope` | `out_of_scope` | fixed text |
| No claims, or none supported | `insufficient_evidence` | "I don't know." and what was withheld |
| All claims supported | `answered` | template sentences |
| Some supported | `partially_answered` | template sentences, plus "Some statements could not be verified and are not shown." |

`limitations` always names the dataset version and fingerprint and the
quotation-only rule, plus the reason for every withheld claim.

## Routed answers, relevance and completeness (Mission 05A)

- A route builds the plan a model would have written, with each claim citing
  the evidence items it needs. The verifier and renderer do not know which
  path made the plan.
- Relevance is structural: entity, predicate, direction, class and section
  against the QuestionSpec. It does not judge whether a quotation answers a
  "why" in a semantic sense. A not-found claim is relevant only for an ID or
  name the user wrote, so a model-invented ID cannot become the subject of a
  not-found answer.
- Completeness lists what the question asked, what was answered, what is
  missing and what the dataset does not have. A partial answer says which
  part is missing in `limitations`.

## Citation repair (opt-in)

`verify_claim(..., citation_policy="repair")`: when a claim is supported by
the evidence the rule used but its citations do not support it, the citation
is replaced with that evidence, only if every cited ID exists in this
request's ledger as ordinary evidence (no invented ID, no not-found or
no-match item, same dataset). The claim is never changed, and the original
citation is kept in `citation_repair`. The default is `strict`, which
rejects such a claim as `invalid_reference`. The comparison of the two
policies is in
[`REPORT.md`](../evaluation/reliability/REPORT.md).

## Budget and repair

- `MAX_STEPS = 6` is unchanged. A repair request uses one of those steps.
- At most one repair per request, and only for a message that is not a plan.
  A plan whose claims are rejected is not repaired: rejected claims are
  withheld.
- Mission 05A: a request deadline of 55 s (inside the API's 60 s). No new
  model call starts when less than 3 s remain; the model client gets the
  remaining time as its timeout. The worker thread is not cancelled when the
  API times out (F-08).
- Verification adds no tool or model calls. Since Mission 05A its record
  cross-checks read the rows the readiness check verified, held in memory,
  instead of querying the source again. Its wall time is in `execution`.

## Guarantees and limits

Guaranteed by construction and tested:

- No claim is shown as a fact unless its rule returned `supported` against
  evidence from this request and the dataset agreed.
- The answer text is template output over supported claims.
- Evidence IDs cannot be forged; tool errors cannot become evidence.
- Verification fails closed when the source is not verified (readiness).

Not guaranteed:

- That supported claims answer the question in a semantic sense. Since
  Mission 05A relevance is checked structurally only (see above).
- That the model retrieved everything relevant (a fact it did not look up is
  `insufficient_evidence`).
- That the dataset is right.
- Anything about claim types outside the implemented twelve.
