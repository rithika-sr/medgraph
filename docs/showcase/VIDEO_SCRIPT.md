# Showcase video: shot list and narration

No video has been produced yet. This machine has no FFmpeg or Playwright, so
the video was not assembled automatically. This script is for a manual
recording of about 2 minutes, using macOS screen recording (Shift-Command-5)
and any editor for cuts and titles.

## Setup

1. Serve the static build, which needs no backend, no credentials and no
   model, and shows no Next.js dev overlay:

   ```bash
   cd web && NEXT_PUBLIC_DATA_MODE=static npm run build && npx next start -p 3100
   ```

2. Open Chrome as a Guest (no extensions, no bookmarks bar, no profile
   picture) at <http://localhost:3100>, or record the hosted demo once it
   serves this version.
3. Set the window content to 1920 × 1080: View > Enter Full Screen on a
   1920 × 1080 display, or record a 1920 × 1080 region. Zoom 100%.
4. Hide the Dock and desktop notifications (Focus mode on). Close every
   terminal and editor window.
5. Pre-scroll nothing. Each shot below starts from a fresh page load.
6. Music: none, or a track you have the rights to.

Every number spoken below is shown on screen at that moment. The agent runs
in the static build are recorded runs, and the page says so; the narration
says so too.

## Shots

| Time | Page and action | On screen | Narration |
| --- | --- | --- | --- |
| 0:00 to 0:08 | Title card, then `/` | "MedGraph" title card over the landing hero | "MedGraph: a knowledge graph that shows what people ask, what it can answer, and why." |
| 0:08 to 0:20 | `/`, scroll slowly to "Start with what people ask." | Coverage bar and the three most asked needs | "Service knowledge is spread across records, articles and procedures, and the same questions come back. Which ones does the knowledge base actually answer? All data here is synthetic." |
| 0:20 to 0:40 | `/questions`, hold on the counts, scroll to the coverage legend, then to Recurring information needs | 1,193 questions, 480 demand records, 141 needs; coverage legend | "A simulated log of 480 service questions groups into 141 information needs. Each need is checked against the dataset: documented, partly documented, or a gap. Labels are assigned by rule and have not been reviewed by a person." |
| 0:40 to 0:55 | Click the Gaps chip, then "Do we have a procedure covering the peristaltic mechanism on the infusion pump at Vellanport?" | Detail panel: SYS-004, PART-0021, "None. No article or procedure in the dataset is about this part." | "Here is a gap: asked 8 times, about a part that exists in the graph, with no article or procedure about it." |
| 0:55 to 1:15 | Click PART-0021 in the detail panel, then the Explore nav item, then Infusion Pump Model IP-3 (or `/entity/ProductSystem/SYS-005` for a denser graph) | Entity page with its relationship graph | "Every record is a node in an ontology: systems, parts, procedures, articles, incidents and work orders, with typed relationships between them." |
| 1:15 to 1:30 | `/entity/Part/PART-0004`, scroll to Reasoning, open the first proof | "Collimator assembly depends on Detector array", R1 transitive, the two stated facts and the axiom | "Some facts are derived. No record says the collimator assembly depends on the detector array; the reasoner derives it, and keeps the proof: two stated facts and one rule." |
| 1:30 to 1:45 | `/agent`, click "What does PART-0004 depend on?", then "Who was assigned to WO-0058, and is it closed?" | Recorded-run label; verified facts with evidence; the withheld claim and its reason | "Answers are lists of claims, each checked against what the tools returned. These are recorded runs. In the second, the local model proposed a claim that failed the check, so it is withheld and the answer is marked partly answered." |
| 1:45 to 1:55 | `/about`, scroll to "Measured, including where it lost." | Retrieval table, the caveat line, 26 of 26, 25 of 25, 17 of 26 | "On 150 development questions, graph signals lift search from .746 to .956 MRR. Embeddings added little on top, so the site serves word matching plus the graph. These results are on the development split only." |
| 1:55 to 2:00 | Title card | "MedGraph" and the repository URL | "MedGraph. Synthetic data, inspectable answers." |

## Checks before publishing the video

- No address bar showing `localhost` if you prefer the hosted URL; never a
  `.env` file, terminal, token or account name.
- Every figure in the narration matches the frame it is spoken over.
- The agent shots show the "Recorded example run · not a live call" label.
- No claim of production readiness, clinical use or human-validated labels.
