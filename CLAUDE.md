# CLAUDE.md — Working rules for MedGraph

These rules are mandatory for every change in this repository.

## 1. Synthetic data only

- MedGraph is a solo portfolio project. **All data is synthetic.**
- Never use any employer's real data, real schema or table names, real product
  names, internal architecture, prompts, or any real employer's internal product names.
- The domain is a generic, invented medical-device field-service world. Every
  entity, name, identifier, and record must be fabricated for this project.

## 2. Git authorship — no AI attribution

- Always use the existing global Git identity. Do not set or override
  `user.name` / `user.email`.
- Never add a `Co-Authored-By` trailer for Claude, Anthropic, or any AI.
- Never add "Generated with Claude Code", "Created with Claude", tool footers,
  promo links, or a robot emoji to any commit message, PR, doc, or source file.
- The `.githooks/commit-msg` hook enforces this; keep it active by running
  `scripts/setup-hooks.sh` after cloning.

## 3. Pre-commit checklist

Before every commit, inspect the staged diff (`git diff --cached`) for:

- secrets (keys, tokens, passwords, connection strings, real `.env` files)
- unrelated or accidental files
- any attribution text (see section 2)

## 4. Commit style

- Use Conventional Commits, concise, e.g. `feat(ontology): add class hierarchy`.

## 5. How to build

- Build in vertical slices: one testable change per commit.
- Before each meaningful action, explain **what** will change, **why**, and
  **how to verify** it.
