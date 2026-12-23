# Screenshot capture guide

How to retake the README images so they come out sharp, in a dark set and a
light set. GitHub shows each reader the set that matches their GitHub theme. The old ones were
blurry because very tall pages were captured whole and then scaled down. The
fix is to shoot at a fixed width and never shrink a tall page to fit: capture
the top section instead.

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

3. **Shoot two full sets: dark first, then light.** The app follows the
   system color scheme. To force it, open DevTools → ⋮ → More tools →
   Rendering → "Emulate CSS media feature prefers-color-scheme", and pick
   `dark` or `light`. Capture all six shots in dark, switch to light, then
   capture all six again with the same viewport, scroll positions and clicks,
   so each pair lines up. Reload the page after switching theme. The agent
   shots need a fresh run in each theme.

4. **Capture the viewport only:** DevTools ⋮ (device toolbar) → "Capture
   screenshot". Do not use "Capture full size screenshot" for these, and do not
   scale an image down afterwards.

5. **Save under the exact filenames below** in `docs/screenshots/`. The dark
   image keeps the existing name and replaces the old file; the light image is
   the same name with `-light` added (for example `landing.jpg` and
   `landing-light.jpg`), so there are 12 files in all. Save high-quality JPEG
   (quality 90 or higher; DevTools gives PNG, so export it from Preview as
   JPEG). If you would rather keep PNG, say so and the README links will be
   changed to `.png` in the same commit.

Every shot: **1280 px wide (DPR 2), high-quality JPG, do NOT scale down a tall
page — if it doesn't fit, capture the top section only.**

## Shot list

### 1. `landing.jpg` (dark) and `landing-light.jpg` (light): landing page

- **URL:** http://localhost:3000/
- **Scroll:** top of the page.
- **In frame:** the top bar with "Home" active, the eyebrow and headline, both
  buttons ("Ask the agent", "Explore the graph"), and the top of the "What it
  does" cards. The full page is about 1410 px tall; capture the top 900 px only.

### 2. `sys-005-proofs-collapsed.jpg` (dark) and `sys-005-proofs-collapsed-light.jpg` (light): reasoning view, proofs collapsed

- **URL:** http://localhost:3000/entity/ProductSystem/SYS-005
- **Scroll:** down until the **Reasoning** heading sits just below the top bar
  (about 650 px down). The heading is not a working jump link yet, so scroll by
  hand.
- **In frame:** the "Reasoning" heading, the **Asserted · 13** panel with all 13
  facts, and the **Inferred · 12** panel header ("R2 · inverse 10, R3 ·
  subclass 2"), with the "Expand all proofs" button and the first several facts
  collapsed.
- **Do not** click "Expand all proofs".

### 3. `sys-005-proofs-expanded.jpg` (dark) and `sys-005-proofs-expanded-light.jpg` (light): one proof expanded

- **URL:** http://localhost:3000/entity/ProductSystem/SYS-005
- **Action:** click **Show proof** on the first inferred fact only,
  `HospitalSite/SITE-001 med:hostsSystem ProductSystem/SYS-005`, which is an
  R2 · inverse fact.
- **Scroll:** the same as shot 2, with the Reasoning heading just below the top
  bar.
- **In frame:** the open proof showing the rule line, "From asserted facts"
  (`SYS-005 med:installedAt SITE-001`), and "Using ontology axioms"
  (`med:hostsSystem owl:inverseOf med:installedAt`), plus a few collapsed facts
  below it for context.
- **Not** all 12 proofs: "Expand all proofs" makes the page about 3350 px tall,
  and that is what came out blurry before.

### 4. `agent-part-0004.jpg` (dark) and `agent-part-0004-light.jpg` (light): dependency answer

- **URL:** http://localhost:3000/agent
- **Action:** click the example chip **"What does PART-0004 depend on?"** and
  wait for the answer (about 10–15 s).
- **In frame:** the question, the answer ("Part PART-0004 depends on Part
  PART-0005 and Part PART-0001."), the **grounded** badge, and the tool trace
  (`get_relationship`, `direction=outgoing`) showing one asserted edge and one
  inferred R1 · transitive edge. The page is about 860 px tall, so it fits.
  Leave "Raw result" closed.

### 5. `agent-fse-001.jpg` (dark) and `agent-fse-001-light.jpg` (light): type answer about an engineer

- **URL:** http://localhost:3000/agent (reload first for a clean page)
- **Action:** click **"Is FSE-001 a Person?"** and wait.
- **In frame:** the question, the answer (FSE-001 is a Person, inferred from
  FieldServiceEngineer), the **grounded** badge, and the top of the
  `reason_about` trace. The page is about 1260 px tall; capture the top 900 px
  only.

### 6. `agent-sys-999.jpg` (dark) and `agent-sys-999-light.jpg` (light): declining an unknown entity

- **URL:** http://localhost:3000/agent (reload first)
- **Action:** click **"Tell me about SYS-999"** and wait.
- **In frame:** the question, the answer ("I don't know about SYS-999. It was
  not found in the system."), the **grounded** badge, and the `get_entity`
  trace with `found: false`. This fits in one screen.

## Checks before committing the new images

- All 12 are the same width and sharp at 100 % zoom, and each dark/light pair
  shows the same framing.
- There is no dev badge, browser UI, cursor, or DevTools in frame.
- The footer reads "API connected" in shots that show it, and nothing shows an
  error state.
- Agent answers come from a local model, so wording can vary slightly between
  runs. Retake any shot whose answer is not **grounded**.

## How the README will show both sets

When the 12 files are in place, each README image becomes a `<picture>` element.
GitHub serves the light file to readers using its light theme and the dark file
to everyone else:

```html
<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/landing-light.jpg">
  <img alt="MedGraph landing page" src="docs/screenshots/landing.jpg">
</picture>
```

The README is switched over in the same commit as the images, so it never links
to a file that does not exist yet.
