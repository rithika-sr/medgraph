"""Claim-level verification of agent answers (Mission 04, ADR 0007).

The model proposes structured claims that cite evidence returned by the tools
in the same request. Deterministic code checks each claim against that
evidence and against the verified dataset, and only claims that pass are
rendered, through fixed templates. No model is called here.

Modules:
- contracts: typed claims, evidence, statuses and the agent response.
- trusted:   an ID-level, read-only view of the verified dataset and ontology.
- ledger:    the request-scoped evidence ledger built from tool results.
- plan:      parses the model's answer plan into claims (never trusted).
- verifier:  the per-claim rules.
- render:    templates and response policies.
"""
