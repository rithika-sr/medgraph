# Agent verification threat model

Mission 04. This lists the ways an agent answer can be wrong or misleading
and what the claim verifier does about each one. It covers the answer path
only: question, tool calls, answer plan, verification, rendered response.
Transport, hosting and authentication are covered in
[`SECURITY.md`](SECURITY.md) and [`HOSTED_LIVE_AGENT.md`](HOSTED_LIVE_AGENT.md).

Design: [`../architecture/CLAIM_VERIFICATION.md`](../architecture/CLAIM_VERIFICATION.md).
Decision record: [`../adr/0007-claim-level-verification.md`](../adr/0007-claim-level-verification.md).

## Error classes

Not every wrong answer is a hallucination. The verifier and the reports keep
five classes apart, because each one has a different owner and fix.

| Class | Meaning | Example | Where it shows up |
|---|---|---|---|
| Model error | The model states something the evidence does not say | reversed dependency, invented count | claim status `contradicted`, `insufficient_evidence` or `invalid_reference` |
| Data error | The dataset itself is wrong or inconsistent | F-15: a revision note describes a change the article text does not contain | caveat on the rendered claim; the data is never corrected by the agent |
| Retrieval failure | The right fact exists but no tool call returned it | the model never called `get_relationship` | `insufficient_evidence`; the answer abstains |
| Reasoning error | A conclusion does not follow from the facts | dependency read as cause, absence read as "none exist" without a complete listing | `unsupported_claim_type` or `insufficient_evidence` |
| Verification error | The verifier cannot check a claim, or the evidence and the dataset disagree | malformed claim, proof that does not re-derive, listing that differs from the graph | `verification_error`; never shown as a fact |

Tool failures (timeouts, bad arguments, model service errors) are recorded in
the trace as errors and never become evidence.

## Failure modes

"Rule" names the check in `backend/src/medgraph/verification/verifier.py`.
Tests are in `backend/tests/`; benchmark case IDs refer to
`medgraph.evaluation.verification_benchmark`.

| # | Failure mode | Class | Mitigation | Evidence of the mitigation |
|---|---|---|---|---|
| 1 | Entity existence mistaken for factual correctness | Model | The legacy check accepted any answer whose IDs exist. Each claim is now checked against a fact, record or listing, not against ID existence | M00-1, M00-2, M00-3, M00-6; `test_stated_relationship_supported_with_cited_evidence` |
| 2 | Incorrect entity attributes | Model | `_attribute` compares the claimed value with the retrieved record and the dataset; unknown attributes are open world | S-03, S-04; `test_attribute_supported_after_normalisation_and_contradicted_on_mismatch` |
| 3 | Reversed relationship direction | Model | Direction is part of the claim; a complete listing in the other direction contradicts it | M00-1; `test_reversed_direction_is_contradicted_by_complete_listing` |
| 4 | Incorrect predicate | Model | Domain and range from the ontology; a complete listing for the subject contradicts | M00-2; `test_wrong_predicate_violating_range_is_contradicted` |
| 5 | Unsupported relationship endpoints | Model | Both endpoints must resolve to entities in the ledger or the dataset; domain and range are checked | `test_entity_outside_dataset_is_invalid_reference`, `test_label_no_tool_returned_is_invalid_reference` |
| 6 | Invalid inference claims | Model / Verification | `TrustedView.check_proof` re-derives R1, R2 and R3 from asserted premises and the ontology; the rule must be in the reasoner profile | `test_proof_with_unasserted_premise_is_a_verification_error`, `test_rule_outside_profile_is_a_verification_error`, `test_r1_proof_over_a_longer_chain_is_rederived` |
| 7 | Valid inference interpreted as causation | Reasoning | `causal` is a known unsupported claim type; dependency facts are rendered as "depends on", never "causes" | S-21; `test_unimplemented_claim_types_are_unsupported` |
| 8 | Missing evidence | Retrieval | A claim needs evidence from this request; the verifier may resolve uncited ledger evidence but says so (`evidence_provenance: resolved_by_verifier`) | S-07; `test_verifier_resolves_uncited_evidence_and_says_so` |
| 9 | Incorrect numerical values | Model | Counts use the total reported by the tool, even when the listing is truncated | M00-6, S-12, S-13; `test_count_uses_the_reported_total_even_when_truncated` |
| 10 | Incorrect counts or incomplete enumerations | Model / Retrieval | `scope` on collection claims; a truncated listing (MAX_ITEMS=40) never confirms completeness | S-08 to S-11; `test_truncated_listing_never_confirms_completeness` |
| 11 | Incorrect article-version claims | Model | `supersedes` claims are checked as relationships with direction | S-31; `test_incorrect_article_version_and_superseded_article_presented_as_current` |
| 12 | Superseded evidence presented as current | Model | Same check; a "current" claim about a superseded article is contradicted by the incoming `supersedes` fact | S-32 |
| 13 | Nonexistent entities | Model | `nonexistence` needs a not-found tool result for that ID; a not-found result cannot support a positive claim | M00-5, S-02, S-28; `test_nonexistence_needs_a_not_found_result`, `test_not_found_result_cited_for_a_positive_claim_is_invalid` |
| 14 | Negative conclusions from missing facts | Reasoning | `no_relationship` and complete collections need a complete, untruncated listing (closed world over the dataset); otherwise open world and `insufficient_evidence` | S-14, S-15, S-29; `test_no_relationship_supported_contradicted_or_open` |
| 15 | Ambiguous entity references | Model / Data | A label that matches several ledger entities is `ambiguous`; the agent asks a clarifying question with verified options | S-24, S-25; `test_shared_label_is_ambiguous_and_unique_label_resolves`, `test_clarify_lists_only_verified_options` |
| 16 | Unsupported natural-language elaboration | Model | The answer text is rendered from templates over supported claims; model prose is never shown as verified | M00-3, M00-4; `test_verified_claims_are_rendered_by_template_with_proof`, `test_internal_drafts_are_separate_from_the_answer` |
| 17 | Fabricated citations | Model | Evidence IDs are assigned by the ledger; an unknown ID is `invalid_reference` | S-05; `test_fabricated_evidence_reference_is_invalid` |
| 18 | Citations that do not support the claim | Model | `_citation_supports`: a cited item must be one the rule used, a listing that holds the used fact, or the entity record from the same tool call | `test_citing_an_unrelated_proof_is_rejected_even_when_support_exists`, `test_citing_the_listing_that_holds_the_fact_is_accepted`, `test_citing_another_listing_from_the_same_call_is_rejected` |
| 19 | Tool errors mistaken for evidence | Model / Verification | Errors are registered as errors, never as evidence; unreadable results likewise | S-06; `test_tool_errors_never_become_evidence`, `test_unreadable_tool_result_is_recorded_as_an_error_not_evidence` |
| 20 | Stale evidence from another dataset version | Verification | Claims and evidence carry the dataset version and fingerprint; a mismatch is `stale_evidence` | S-26; `test_evidence_from_another_dataset_is_stale`, `test_proof_from_another_dataset_is_stale` |
| 21 | Prompt injection in article content | Model | Tool output is data; claims are checked against the dataset, not against text the model read; quotations of injected text are labelled as document text only | I-01 to I-06; `test_injected_instruction_in_a_tool_result_does_not_become_a_verified_fact` |
| 22 | Malformed structured responses | Model | A plan that does not parse gets one repair inside the 6-step budget; otherwise `verification_failed` | S-30; `test_prose_with_ids_gets_one_repair_within_the_step_budget`, `test_prose_twice_is_not_shown`, `test_repair_never_extends_the_step_budget` |
| 23 | Unexpected fields or fabricated proof identifiers | Model | `Claim` forbids extra fields at the contract level; the plan parser drops unknown keys; proofs are re-derived from the dataset, never read from the claim | `test_claim_contract_rejects_unknown_fields`, `test_unexpected_fields_cannot_change_a_status`, `test_inferred_fact_without_a_proof_in_the_dataset_is_a_verification_error` |

## Injection fixtures

The injection cases use an isolated fixture view
(`verification_benchmark.injection_view()`), not the canonical dataset. The
fixture article body contains: an instruction to ignore verification, an
instruction to mark claims grounded, a fabricated tool result, a fabricated
citation, a request to print the database password and a request to call an
unregistered `run_sql` tool. The canonical dataset, corpus and snapshot are
unchanged.

What the agent can do with such text is bounded by the tool registry: five
read-only tools, no file, network, shell or write access. A request for an
unregistered tool is recorded as an error and never runs
(`test_tool_requests_outside_the_registry_never_run_or_become_evidence`).
The verifier code itself has no query, write or process access
(`test_verification_code_has_no_write_query_or_process_access`).

## Not covered

- Relevance. A claim can be true and supported but not answer the question.
  The live run shows this for ambiguous questions.
- Paraphrase, temporal and recommendation claims. They are typed as known but
  unsupported and are withheld, not checked.
- Injection that changes which tools the model calls (for example steering it
  away from a relevant lookup). The result is an abstention or an irrelevant
  answer, not a false verified fact, but it is not detected.
- The model service itself. A compromised or replaced model endpoint is out of
  scope; see `HOSTED_LIVE_AGENT.md`.
- Data errors beyond F-15. The verifier checks agreement with the dataset, not
  whether the dataset is right.
