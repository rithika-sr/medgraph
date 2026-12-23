# CLAUDE.md: working rules for MedGraph

Rules for every change to this repository, by a person or a coding agent.
The [developer guide](docs/DEVELOPER_GUIDE.md) explains the workflows.

## Data and confidentiality

- **All data is synthetic.** Every site, person, system, part, record and
  document is invented for this project. Never add any real organization's
  data, schema or table names, product names, prompts, documents or internal
  architecture.
- Never commit secrets: `backend/.env`, `web/.env.local`, keys, tokens or
  connection strings. Never print credential values or put them in a command.
- Snowflake is read through the SELECT-only `MEDGRAPH_READER` role. Loading,
  reloading or any destructive database operation needs the maintainer's
  explicit approval.

## Evaluation integrity

- Follow [EVALUATION_PROTOCOL.md](docs/evaluation/EVALUATION_PROTOCOL.md):
  tune on `dev` only; never tune on `heldout` or `challenge`.
- Answer keys under `data/questions/` are never read at runtime or shipped in
  the static snapshot. Tests enforce both; never weaken them.
- bench-v1 is public, so results on it are never called blind. Labels are
  rule-derived and unreviewed; never call them human-validated.
- Report measured results only, with the split and run they came from.
  Keep failed and unfavourable results.

## Quality gates

Run before every commit that touches the area:

- `cd backend && uv run pytest`
- `cd web && npm run lint && npm run build`
- `uv run python -m medgraph.corpus check` and
  `uv run python -m medgraph.manifest --check` when data or the corpus changes
- `uv run python -m medgraph.insights --check` when the snapshot or corpus
  changes

Never delete or weaken a test to make a change pass.

## Git workflow

- Conventional Commits (`feat(api): ...`, `fix(web): ...`, `docs: ...`), one
  testable change per commit.
- Use the existing global Git identity. Run `scripts/setup-hooks.sh` after
  cloning; the commit-msg hook rejects tool-generated footers and co-author
  trailers.
- Before committing, read the staged diff for secrets, `.env` files and
  unrelated files.
- Push only `main`, fast-forward. Never force-push, push tags, use `--all` or
  `--mirror`, or rewrite published history. A push to `main` redeploys the
  static demo.

## Documentation

- Docs move with code: update counts, routes, commands and results in the
  same commit. Regenerate diagrams with
  `python3 docs/architecture/diagrams/source/diagrams.py`.
- No em dashes, no marketing language, no production-readiness claims.
