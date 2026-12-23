# Showcase video: recording script

No video file exists yet. This machine has no FFmpeg or Playwright, so the
video is recorded by hand with macOS screen recording. Every scene below was
checked against the static build on 2026-12-23: the URLs, the text to click
and the expected results are what the site shows.

Length: about 1 minute 55 seconds, 10 scenes.

## Recording setup

1. **Site.** Use the public demo, <https://medgraph-sand.vercel.app>, once it
   serves this release (the Questions page loads). Otherwise serve the same
   static build locally, which needs no backend, no credentials and no model:

   ```bash
   cd web && NEXT_PUBLIC_DATA_MODE=static npm run build && npx next start -p 3100
   ```

   and use <http://localhost:3100>. Below, `BASE` means whichever you use.
2. **Browser.** Chrome, Guest window (no extensions, no bookmarks bar, no
   profile picture), zoom 100%, light appearance.
3. **Size.** Window content 1920 × 1080: on a 1920 × 1080 display use
   View > Enter Full Screen; on a larger display, record a 1920 × 1080 region.
4. **Desktop.** Turn on a Focus mode so no notifications appear, hide the Dock,
   close terminals and editors.
5. **Recorder.** Press Shift-Command-5, choose Record Selected Portion, set it
   to the browser content area, Options > no microphone (record narration
   separately), Show Mouse Clicks on.
6. **Before each scene,** load the scene URL fresh and wait 2 seconds before
   starting the clip. Record each scene as its own clip; cut them together
   with plain cuts or short crossfades.
7. **Pace.** Scroll with the trackpad, slowly and once. Pause 1 second on each
   result before cutting.
8. **Audio.** Narration only, or music you hold the rights to.

## Scenes

### 1. Home (0:00 to 0:10)

- **URL:** `BASE/`
- **Initial state:** top of the page, fresh load.
- **Interaction:** none. Let the demo below the buttons play; it stops on
  step 3, Inference.
- **On-screen heading:** "Knowledge that shows its work."
- **Expected result:** three part records, two "depends on" arrows, and a
  dashed "depends on · inferred" arc from PART-0004 to PART-0001.
- **Narration:** "MedGraph is a knowledge graph for medical device field
  service. It shows what people ask, what the knowledge base can answer, and
  why each answer is true. Everything here is synthetic data."

### 2. Question Intelligence (0:10 to 0:25)

- **URL:** `BASE/questions`
- **Initial state:** top of the page.
- **Interaction:** hold 3 seconds on the counts, then scroll to "Can the
  knowledge base answer it?" and hold on the bar and legend.
- **On-screen heading:** "What people ask."
- **Expected result:** 1,193 questions in the corpus, 480 demand records
  (277 sessions), 141 information needs (290 distinct wordings), 133 asked
  about a gap (33 needs), Jun 2026 to Nov 2026. Legend: Documented 204
  records, Documentation gap 133 records, Not in the dataset 83 records.
- **Narration:** "A simulated log of 480 service questions groups into 141
  recurring information needs. Each need is checked against the dataset:
  documented, partly documented, or a gap. These labels are assigned by rule
  and have not been reviewed by a person."

### 3. Embedding clusters (0:25 to 0:37)

- **URL:** `BASE/questions` (continue from scene 2)
- **Initial state:** as scene 2 ended.
- **Interaction:** scroll past "What kind of answer people want" (pause 2
  seconds on its first line) to "Groups found from the wording".
- **On-screen heading:** "Groups found from the wording"
- **Expected result:** "57 groups, 10 of them single questions", "adjusted
  Rand index 0.38"; the first group has 79 records and 60 wordings about
  incident root causes.
- **Narration:** "The intents above are twelve predefined categories. These
  groups are different: a local embedding model clustered the 290 wordings by
  meaning, with no labels as input, and found 57 groups."

### 4. A documentation gap (0:37 to 0:50)

- **URL:** `BASE/questions`
- **Initial state:** scrolled to "Recurring information needs".
- **Interaction:** click the **Gaps 33** chip, then click "Do we have a
  procedure covering the peristaltic mechanism on the infusion pump at
  Vellanport?" (third in the list, asked 8 times).
- **On-screen heading:** "Recurring information needs"
- **Expected result:** the detail panel shows "Documentation gap", asked 8
  times in 7 sessions, equipment SYS-004 Infusion Pump Model IP-3 and
  PART-0021 Peristaltic mechanism, and "None. No article or procedure in the
  dataset is about this part."
- **Narration:** "Here is a gap. Technicians asked 8 times for a procedure for
  this infusion pump part. The part is in the graph, but no article or
  procedure covers it."

### 5. Graph exploration (0:50 to 1:02)

- **URL:** click **SYS-004** in the detail panel, or open
  `BASE/entity/ProductSystem/SYS-004`
- **Initial state:** top of the entity page.
- **Interaction:** scroll to "Connections" and hold on the graph; hover one
  node.
- **On-screen heading:** "Infusion Pump Model IP-3"
- **Expected result:** serial number SN-452944, installed at SITE-005, and a
  relationship graph with its site, parts and incidents; the legend shows
  Stated and Inferred.
- **Narration:** "Every record is a node in an ontology: sites, systems,
  parts, procedures, articles, incidents and work orders, joined by typed
  relationships."

### 6. Inference proof (1:02 to 1:17)

- **URL:** `BASE/entity/Part/PART-0004`
- **Initial state:** top of the page.
- **Interaction:** scroll to "Reasoning", then click **Show proof** under
  "Collimator assembly depends on Detector array".
- **On-screen heading:** "Collimator assembly", then "Reasoning"
- **Expected result:** tag "R1 · transitive"; "Because the data says
  PART-0004 med:dependsOn PART-0005, PART-0005 med:dependsOn PART-0001"; "And
  the ontology says med:dependsOn rdf:type owl:TransitiveProperty".
- **Narration:** "Some facts are derived. No record says the collimator
  assembly depends on the detector array. The reasoner derives it and keeps
  the proof: two stated facts and one rule."

### 7. Evidence-backed answer, no model (1:17 to 1:29)

- **URL:** `BASE/agent`
- **Initial state:** top of the page; the notice says the live agent is not
  running in the hosted demo and the runs below are recorded.
- **Interaction:** click the chip **What does PART-0004 depend on?** and
  scroll to the answer.
- **On-screen heading:** "Ask the graph."
- **Expected result:** "Recorded example run · not a live call · fixed graph
  route, no model"; "Answered from verified claims. 2 of 2 proposed claims
  verified"; "Direct query"; the inferred fact shows rule R1 and its sources.
- **Narration:** "Answers are lists of claims, each checked against what the
  tools returned. This recorded run took a fixed graph route with no model
  call."

### 8. Model-assisted answer with a withheld claim (1:29 to 1:43)

- **URL:** `BASE/agent`
- **Initial state:** as scene 7 ended, scrolled to the top of the chips.
- **Interaction:** click the chip **Who was assigned to WO-0058, and is it
  closed?** and scroll until "Proposed by the model, not shown as fact" is in
  view.
- **On-screen heading:** "Ask the graph."
- **Expected result:** "model-assisted (qwen2.5:7b)"; "Partly answered. Only
  verified claims are shown"; "1 of 2 proposed claims verified"; "3 model
  calls"; the withheld claim `classification: WO-0058 "in_progress"` with
  "invalid reference: med:in_progress is not a class in the ontology".
- **Narration:** "This recorded run used a local model. It proposed two
  claims. One is backed by a tool result. The other used a class that is not
  in the ontology, so it is withheld and the answer is marked partly
  answered."

### 9. Retrieval results (1:43 to 1:54)

- **URL:** `BASE/about`
- **Initial state:** top of the page.
- **Interaction:** scroll to "Measured, including where it lost." and hold on
  the table and the note under it.
- **On-screen heading:** "Measured, including where it lost."
- **Expected result:** BM25 .746, Dense .818, Hybrid .793, BM25 + graph
  (served) .956, Dense + graph .970, Hybrid + graph .960; the note says
  "Development split only, scored against rule-derived labels"; below it,
  26 of 26, 25 of 25 and 17 of 26.
- **Narration:** "On 150 development questions, graph signals raise search
  from .746 to .956 mean reciprocal rank. Embeddings add little on top, so the
  site serves word matching plus the graph. These are development-set
  results."

### 10. Closing (1:54 to 2:00)

- **URL:** `BASE/`
- **Initial state:** top of the page, demo stopped on Inference.
- **Interaction:** none; fade to a plain white title card reading "MedGraph"
  with the repository URL, github.com/rithika-sr/medgraph.
- **On-screen heading:** "Knowledge that shows its work."
- **Narration:** "MedGraph. Synthetic data, answers you can inspect."

## Full narration (about 290 words)

MedGraph is a knowledge graph for medical device field service. It shows what
people ask, what the knowledge base can answer, and why each answer is true.
Everything here is synthetic data.

A simulated log of 480 service questions groups into 141 recurring
information needs. Each need is checked against the dataset: documented,
partly documented, or a gap. These labels are assigned by rule and have not
been reviewed by a person.

The intents above are twelve predefined categories. These groups are
different: a local embedding model clustered the 290 wordings by meaning,
with no labels as input, and found 57 groups.

Here is a gap. Technicians asked 8 times for a procedure for this infusion
pump part. The part is in the graph, but no article or procedure covers it.

Every record is a node in an ontology: sites, systems, parts, procedures,
articles, incidents and work orders, joined by typed relationships.

Some facts are derived. No record says the collimator assembly depends on the
detector array. The reasoner derives it and keeps the proof: two stated facts
and one rule.

Answers are lists of claims, each checked against what the tools returned.
This recorded run took a fixed graph route with no model call.

This recorded run used a local model. It proposed two claims. One is backed
by a tool result. The other used a class that is not in the ontology, so it
is withheld and the answer is marked partly answered.

On 150 development questions, graph signals raise search from .746 to .956
mean reciprocal rank. Embeddings add little on top, so the site serves word
matching plus the graph. These are development-set results.

MedGraph. Synthetic data, answers you can inspect.

## Before publishing the video

- Each figure in the narration is on screen when it is spoken.
- The agent scenes show "Recorded example run · not a live call".
- No terminal, `.env` file, token, account name or notification is visible.
- No claim of production readiness, clinical use or human-validated labels.
