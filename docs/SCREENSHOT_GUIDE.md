# Screenshot capture guide

How to retake the six README images so they come out sharp. The site is
light only, so there is one set. The old images were blurry because tall
pages were captured whole and then scaled down. The fix is to shoot at a fixed
width and never shrink a tall page to fit: capture the top section instead.

## Before you start

1. **Run the production build, not the dev server.** `next start` shows no
   Next.js dev badge and has no dev overlays, so nothing needs hiding.

   ```bash
   cd backend && uv run uvicorn medgraph.api.app:app --port 8000
   ```
   ```bash
   cd web && npm run build && npm start
   ```

   Ollama must be running with `OLLAMA_CONTEXT_LENGTH=8192` for the agent shots.
   The footer should read "API connected" before you capture anything.

2. **Set the viewport in Chrome DevTools.** Open DevTools, turn on the device
   toolbar (Cmd+Shift+M), choose "Responsive", and set **1280 × 900**. In the
   toolbar's ⋮ menu, show "device pixel ratio" and set it to **2**, which gives
   a 2560 px wide image that stays crisp on high-density screens.

3. **Let the page settle.** The landing page draws its graph in over about a
   second. Wait for it to finish, and keep the mouse off the page so no hover
   state is captured.

4. **Capture the viewport only:** DevTools ⋮ (device toolbar) → "Capture
   screenshot". Do not use "Capture full size screenshot" for these, and do not
   scale an image down afterwards.

5. **Save under the exact filenames below** in `docs/screenshots/`, replacing
   the old files. The README links point at `.jpg`, so save high-quality JPEG
   (quality 90 or higher; DevTools gives PNG, so export it from Preview as
   JPEG). If you would rather keep PNG, say so and the README links will be
   changed to `.png` in the same commit.

Every shot: **1280 px wide (DPR 2), high-quality JPG, do NOT scale down a tall
page. If it doesn't fit, capture the top section only.**

## Shot list

### 1. `landing.jpg`: landing page

- **URL:** http://localhost:3000/
- **Wait:** the demo under the headline plays once and stops at step 3,
  **Inference**. Do not click anything.
- **In frame:** the headline, the two buttons, and the whole demo: the three
  part records, the two solid "depends on" links, and the dashed "depends on ·
  inferred" arc from the collimator assembly to the detector array.

### 2. `sys-005-proofs-collapsed.jpg`: reasoning view, proofs collapsed

- **URL:** http://localhost:3000/entity/ProductSystem/SYS-005
- **Scroll:** down until the **Reasoning** heading sits just below the top bar.
- **In frame:** the "Reasoning" heading, the **Stated · 13** panel, and the
  **Inferred · 12** panel ("R2 · inverse 10, R3 · subclass 2"), with the "Show
  all proofs" button and the first facts collapsed.
- **Do not** click "Show all proofs".

### 3. `sys-005-proofs-expanded.jpg`: one proof expanded

- **URL:** http://localhost:3000/entity/ProductSystem/SYS-005
- **Action:** click **Show proof** on the first inferred fact only,
  `SITE-001 med:hostsSystem SYS-005` (R2 · inverse).
- **Scroll:** the same as shot 2.
- **In frame:** the open proof: the rule line, "Because the data says"
  (`SYS-005 med:installedAt SITE-001`) and "And the ontology says"
  (`med:hostsSystem owl:inverseOf med:installedAt`).
- **Not** all 12 proofs: that makes the section very tall, which is what came
  out blurry before.

### 4. `agent-part-0004.jpg`: dependency answer

- **URL:** http://localhost:3000/agent
- **Action:** click the example **"What does PART-0004 depend on?"** and wait
  for the answer (about 10 to 15 s).
- **Scroll:** down until the question bubble sits just below the top bar.
- **In frame:** the question, the answer ("Part PART-0004 depends on Part
  PART-0005 and Part PART-0001."), **grounded**, and the `get_relationship`
  step of "How it answered" with one asserted and one inferred edge. Leave
  "Raw result" closed.

### 5. `agent-fse-001.jpg`: type answer about an engineer

- **URL:** http://localhost:3000/agent (reload first for a clean page)
- **Action:** click **"Is FSE-001 a Person?"** and wait.
- **Scroll:** as in shot 4.
- **In frame:** the question, the answer (FSE-001 is a Person, inferred from
  FieldServiceEngineer), **grounded**, and the top of the `reason_about` step.

### 6. `agent-sys-999.jpg`: declining an unknown entity

- **URL:** http://localhost:3000/agent (reload first)
- **Action:** click **"Tell me about SYS-999"** and wait.
- **Scroll:** as in shot 4.
- **In frame:** the question, the answer ("I don't know about SYS-999. It was
  not found in the system."), **grounded**, and the `get_entity` step with
  `found: false`.

## Checks before committing the new images

- All six are the same width and sharp at 100 % zoom.
- There is no dev badge, browser UI, cursor, or DevTools in frame.
- Nothing shows an error state.
- Agent answers come from a local model, so wording can vary slightly between
  runs. Retake any shot whose answer is not **grounded**.
