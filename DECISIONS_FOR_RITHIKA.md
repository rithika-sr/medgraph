# Decisions for Rithika

Running log of the unattended quality-and-polish session (2026-12-22).
Everything here is local: no remote was added, nothing was pushed, published,
deployed, or built into an image.

## 1. Pre-push audit report (read-only)

Run against `refs/heads/main` (18 commits). The backup tag
`refs/tags/pre-rewrite-backup` was excluded from the "live history" searches
on purpose: it still holds the original commits and must never be pushed.

| # | Check | Result |
|---|-------|--------|
| R | History rewrite of the employer product name | **PASS** |
| 1 | Secrets | **PASS** |
| 2 | Real-world / employer names | **PASS, with one open item** (see 2b) |
| 3 | Authorship and attribution | **PASS** |
| 4 | Repository hygiene | **PASS** |

### R. Rewrite verification — PASS

- Searching every blob of the 18 live commits for the employer product name
  (case-insensitive) finds nothing. The working tree and all live commit
  messages are also clean.
- `CLAUDE.md` line 9 now reads "...or any real employer's internal product
  names." That is the only content change: diffing the backup tag against
  `main` shows exactly 2 changed lines, both in `CLAUDE.md`.
- Commit count is unchanged at 18 on both. Authors, committers, dates,
  messages, and per-commit file lists are identical before and after.
- The old commits are still reachable locally through three things:
  - the backup tag;
  - the reflog;
  - `.git/filter-repo/`.

  That is expected and harmless as long as only `main` is pushed (see section 5).

### 1. Secrets — PASS

- `backend/.env` and `web/.env.local` were never committed in any commit. The
  only tracked env files are the two `.env.example` templates, which hold
  placeholders.
- The real Snowflake account, user, and password values have 0 hits. The
  search covered full values and segments, case-insensitively, across file
  content, commit messages, and author fields.
- All hits for secret-shaped patterns are benign:
  - placeholders;
  - code that reads environment variables;
  - the test value `api_key="fake"`;
  - rule text in `CLAUDE.md` and `.gitignore`;
  - the `js-tokens` npm package name.

### 2. Real-world / employer names

- 2a. **PASS.**
  - The employer product name is gone from live history (see R).
  - Searches for real medical-device company names and CRM platform names
    return 0.
  - All site, engineer, and system names are invented.
- 2b. **OPEN — needs you.** I could not search for employer-specific internal
  terms (team names, internal tool names, schema/table names) because I don't
  know them. Please run your own list against live history before pushing:

  ```bash
  git grep -i -E 'term1|term2|term3' $(git rev-list main)
  ```

### 3. Authorship and attribution — PASS

- Across all refs, all 72 author and committer entries are the single global
  identity.
- Commit messages contain 0 attribution trailers, 0 tool footers, and 0 robot
  emoji.
- Matches in file content are expected rule text only:
  - `.githooks/commit-msg`, which holds the blocking patterns;
  - `CLAUDE.md`, which holds the rules themselves.
- `web/package-lock.json` has 0 hits.

### 4. Repository hygiene — PASS

- `git check-ignore` confirms that ignore rules cover:
  - `backend/.env`
  - `web/.env.local`
  - `web/node_modules`
  - `web/.next`
  - `backend/.venv`
  - `__pycache__/`
  - `*.pyc`
  - `.DS_Store`
- No tracked file matches `node_modules`, `.venv`, `.next/`, `__pycache__`,
  `*.pyc`, `.env`, `dist/` or `build/`.
- 70 tracked files at the start of this session, on branch `main`.
  `git remote -v` is empty.
- The commit-msg hook is active (`core.hooksPath=.githooks`).

## 2. What was completed

There is one commit per item. Before each commit I ran the offline suite
(`uv run pytest`, green every time, now 153 passed and 23 live tests skipped)
and the staged-diff scan:

- forbidden paths;
- attribution;
- secret patterns;
- the employer product name.

All four were clean every time.

| Commit | What | How it was verified |
|--------|------|---------------------|
| `docs: rewrite README...` | New README covering pitch, Mermaid architecture, screenshots, stack, key decisions, limitations, setup, and the synthetic-data statement. `ARCHITECTURE.md` now carries an "original design note" banner instead of "DRAFT, nothing built yet". | Every command, count, and file path in it was checked against the code: 865 asserted / 813 inferred triples, the env flag names, Node >= 20.9 from Next's `engines`. |
| `chore: add MIT license` | MIT, 2026, Rithika Sankar Rajeswari. | — |
| `fix(snowflake): set keep-alive...` | `enable_server_session_keep_alive_auto_detection=True` passed explicitly, plus 7 offline client tests. | Read connector 5.4.0's source. Resolved logout options are identical with and without the explicit value; only the FutureWarning disappears. A read-only live check (`SELECT CURRENT_VERSION()` with `-W error::FutureWarning`) succeeded. |
| `docs(backend): add docstrings...` | Docstrings and type hints on public functions. | Agent tool schemas + system prompt are **byte-identical** before and after (snapshot diff). |
| `test: add offline tests...` | 14 tests: SQL splitting, idempotency of all three setup scripts, loader/DDL/dataset agreement, bound-parameter inserts, LLM config defaults and overrides. | Additive only; no existing test was touched. |
| `ci: run offline backend tests...` | `.github/workflows/ci.yml`: backend (`uv sync --locked`, `pytest`, live tests off) and web (`npm ci`, lint, build on Node 24); read-only token permissions. | YAML parsed with Ruby. Both jobs' steps run on a clean `git archive` of HEAD with **no `.env`**: 153 passed; lint and build green. |
| `build: add backend Dockerfile...` | `backend/Dockerfile` (built from repo root, non-root, healthcheck), `.dockerignore` (excludes all `.env` files), `docker-compose.yml` (API only; Snowflake and Ollama external). | `docker compose config -q` passes on the clean copy. **Image not built** (see section 3). |
| `docs: add deployment plan...` | `DEPLOYMENT.md`: service user + key-pair, hosted-model swap, API hardening, checklist. | Plan only. |

## 3. What was skipped, and why

- **Docker images were not built or run.** The Docker daemon (Colima) was not
  running, and starting it and pulling base images is outside "free and quick
  unattended". Neither the Dockerfile nor the healthcheck has been exercised.
  Next step: `docker compose up --build`, then `curl localhost:8000/health`.
- **`read_only: true` was removed from compose before committing.** The
  Snowflake connector may write caches under `$HOME`, and I could not test it.
  It is listed in DEPLOYMENT.md as hardening to verify.
- **Error handling: no changes.** I found nothing that was both clearly unsafe
  and safe to change without altering behaviour:
  - the API already maps the LLM failures to 503/504;
  - the repository refuses non-SELECT statements;
  - connections close on error.

  I left it as is rather than guess.
- **The remaining pytest warning was left alone.** It is
  `UserWarning: Code: _mock_name is not defined in namespace XSD`, and it is
  third-party: pytest introspects rdflib's closed `XSD` namespace. It is
  harmless, and silencing it would mean a filter in pytest config. Your call.
- **The npm `ERESOLVE` warning was left alone.** It is a peer-range warning:
  `eslint-config-next@16.5.3` pulls `eslint-plugin-import@2.32.0`, which
  doesn't list ESLint 10. It is a warning only; `npm ci`, lint, and build all
  succeed. I did not change dependencies.
- **Docstrings on agent tool-argument models were skipped on purpose.**
  pydantic would copy them into the JSON schema the LLM sees, changing agent
  behaviour. Each model got a comment explaining this instead.

## 4. Needs your review

1. **Employer-specific terms (audit 2b):** run your own term list against
   `main` before pushing (command in section 1).
2. **README tone and claims.** It is your portfolio's front page; read it
   once. Check in particular "Why it's interesting" and "Design notes and
   limitations".
3. **CI action versions.** I pinned these from memory, without network access:
   - `actions/checkout@v4`
   - `astral-sh/setup-uv@v6`
   - `actions/setup-node@v4`

   They exist, but newer majors may be out. Also check the Node 24 choice
   (local is 26; Next needs >= 20.9). CI has not run on GitHub yet; it will on
   the first push.
4. **Dockerfile pins:** `python:3.14-slim` and `ghcr.io/astral-sh/uv:0.13.13`
   (matching local uv). They are unbuilt; see section 3.
5. **OpenAPI now has descriptions.** The endpoint docstrings appear as
   descriptions in `/docs`. This is metadata only, but it does change the
   OpenAPI document.

## 5. Final state

- Branch `main`: 27 commits (18 before this session, 8 new, and this log).
  `git remote -v` is empty, and nothing was pushed, published, or deployed.
- `refs/tags/pre-rewrite-backup` is intact at `00eec69`.
- Hook active: `core.hooksPath=.githooks`, `commit-msg` executable.
- Every commit from this session uses the existing global identity, with no
  attribution.
- Working tree clean after this file is committed.

## 6. Exact next step

A **supervised** pre-push audit, then push `main` only:

1. Do section 4 items 1 and 2.
2. Re-run the identity, attribution, and secret checks over `main` (the
   commands from the audit), including the 9 commits added today.
3. Create the empty GitHub repository and add it as the remote.
4. Push **only `main`**:

   ```bash
   git push -u origin main
   ```

   Never use `--tags`, `--all`, or `--mirror`: the `pre-rewrite-backup` tag
   still contains the original commits and must never leave this machine.
5. Watch the first CI run. Then, once you're sure the rewrite is good, decide
   whether to keep or delete the backup tag locally. That decision is yours;
   I did not touch it.
