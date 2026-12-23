#!/usr/bin/env node
// Capture the README screenshots from a running MedGraph site with headless
// Chrome, driven over the DevTools protocol. No npm dependencies: Node 22+
// (built-in fetch and WebSocket) and an installed Chrome or Chromium.
//
//   node scripts/capture-screenshots.mjs                 # all shots
//   node scripts/capture-screenshots.mjs landing agent-part-0004
//
// Environment:
//   BASE_URL     site to capture (default http://localhost:3000). Use a
//                production build (npm run build && npm start) so no dev
//                overlay appears. The agent shots need live mode, the API and
//                a local model; everything else also works in static mode.
//   CHROME_PATH  browser binary (default: Google Chrome on macOS).
//   OUT_DIR      output directory (default docs/screenshots).
//
// Each shot is a PNG at device pixel ratio 2 (3 for the phone shot), then
// converted to JPEG with macOS `sips` when it is available.

import { spawn, spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const BASE_URL = (process.env.BASE_URL ?? "http://localhost:3000").replace(/\/+$/, "");

/** Click the example chip with this question: the live page and the recorded runs order them differently. */
const clickChip = (question) =>
  `[...document.querySelectorAll('[data-testid=example-chip]')].find((b) => b.innerText.trim() === ${JSON.stringify(question)})?.click()`;
const CHROME =
  process.env.CHROME_PATH ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const OUT_DIR = resolve(process.env.OUT_DIR ?? "docs/screenshots");
const PORT = 9333;

const DESKTOP = { width: 1440, height: 1000, deviceScaleFactor: 2, mobile: false };
const PHONE = { width: 390, height: 844, deviceScaleFactor: 3, mobile: true };

// Scroll so an element sits just below the sticky header.
const scrollTo = (selector, offset = 24) =>
  `(() => { const el = document.querySelector(${JSON.stringify(selector)});
    window.scrollTo(0, el.getBoundingClientRect().top + scrollY - 56 - ${offset}); })()`;

const SHOTS = [
  {
    name: "landing",
    path: "/",
    viewport: DESKTOP,
    // The demo plays once and stops at step 3, Inference.
    ready: `document.querySelector('[data-testid=reasoning-demo]')?.dataset.stage === 'inference'`,
  },
  {
    name: "questions",
    path: "/questions",
    viewport: DESKTOP,
    ready: `!!document.querySelector('[data-testid=coverage-bar]')`,
  },
  {
    name: "questions-gap",
    path: "/questions",
    viewport: DESKTOP,
    // Scenario B: the infusion pump peristaltic mechanism, a documentation gap.
    before: `(async () => {
      const pick = (sel, text) => [...document.querySelectorAll(sel)].find((b) => b.innerText.trim().startsWith(text));
      pick('button', 'Gaps')?.click();
      await new Promise((r) => setTimeout(r, 400));
      [...document.querySelectorAll('[data-testid=need-list] button')]
        .find((b) => b.innerText.includes('peristaltic mechanism on the infusion pump'))?.click();
      return true;
    })()`,
    ready: `document.querySelector('[data-testid=need-detail]')?.innerText.includes('peristaltic')`,
    act: scrollTo("[data-testid=need-list]", 132),
  },
  {
    name: "entity-graph",
    path: "/entity/ProductSystem/SYS-005",
    viewport: DESKTOP,
    ready: `document.querySelectorAll('#relationships-heading ~ * a span.truncate, section a span.truncate').length > 5`,
    act: scrollTo("#relationships-heading", 8),
  },
  {
    name: "entity-record",
    path: "/entity/Part/PART-0004",
    viewport: DESKTOP,
    ready: `!!document.querySelector('#entity-heading') && document.querySelectorAll('section a span.truncate').length > 3`,
    act: `window.scrollTo(0, 64)`,
  },
  {
    name: "reasoning-proof",
    path: "/entity/Part/PART-0004",
    viewport: DESKTOP,
    // Wait for record names, so each inferred fact reads as a sentence, not IDs.
    ready: `(document.querySelector('[data-testid=inferred-fact] p')?.innerText ?? 'PART-0').match(/^[A-Z]+-\\d/) === null`,
    act: `(() => { document.querySelector('[data-testid=proof]').open = true; ${scrollTo("#reasoning-heading", 8)} })()`,
  },
  {
    name: "agent-part-0004",
    path: "/agent",
    viewport: DESKTOP,
    before: clickChip("What does PART-0004 depend on?"),
    ready: `['ok', 'recorded'].includes(document.querySelector('[data-testid=agent-result]')?.dataset.state)`,
    act: scrollTo("form, [data-testid=static-agent-notice]", 24), // the live form, or the recorded-runs notice
    timeoutMs: 90_000,
  },
  {
    name: "agent-sys-999",
    path: "/agent",
    viewport: DESKTOP,
    before: clickChip("Tell me about SYS-999"),
    ready: `['ok', 'recorded'].includes(document.querySelector('[data-testid=agent-result]')?.dataset.state)`,
    act: `window.scrollTo(0, 0)`, // short page: the whole run fits from the top
    timeoutMs: 90_000,
  },
  {
    name: "agent-withheld",
    path: "/agent",
    viewport: DESKTOP,
    // Scenario D: a model-assisted run where one proposed claim is withheld.
    before: clickChip("Who was assigned to WO-0058, and is it closed?"),
    ready: `['ok', 'recorded'].includes(document.querySelector('[data-testid=agent-result]')?.dataset.state)`,
    act: scrollTo("[data-testid=agent-result]", 24),
    timeoutMs: 90_000,
  },
  {
    name: "how-it-works",
    path: "/about",
    viewport: DESKTOP,
    ready: `!!document.querySelector('[data-testid=architecture]')`,
  },
  {
    name: "retrieval-results",
    path: "/about",
    viewport: DESKTOP,
    ready: `!!document.querySelector('[data-testid=retrieval-table]')`,
    act: scrollTo("[data-testid=retrieval-table]", 260),
  },
  {
    name: "mobile-demo",
    path: "/",
    viewport: PHONE,
    // The demo plays when half of it is on screen; on a phone it starts below the fold.
    before: scrollTo("[data-testid=reasoning-demo]", 12),
    ready: `document.querySelector('[data-testid=reasoning-demo]')?.dataset.stage === 'inference'`,
    act: scrollTo("[data-testid=reasoning-demo]", 12),
  },
];

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function connect(wsUrl) {
  const ws = new WebSocket(wsUrl);
  await new Promise((ok, fail) => {
    ws.onopen = ok;
    ws.onerror = fail;
  });
  let id = 0;
  const pending = new Map();
  const listeners = new Set();
  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    if (msg.id && pending.has(msg.id)) {
      const { ok, fail } = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? fail(new Error(msg.error.message)) : ok(msg.result);
    } else {
      for (const fn of listeners) fn(msg);
    }
  };
  const send = (method, params = {}) =>
    new Promise((ok, fail) => {
      pending.set(++id, { ok, fail });
      ws.send(JSON.stringify({ id, method, params }));
    });
  const once = (method) =>
    new Promise((ok) => {
      const fn = (msg) => {
        if (msg.method === method) {
          listeners.delete(fn);
          ok(msg.params);
        }
      };
      listeners.add(fn);
    });
  return { send, once, close: () => ws.close() };
}

async function evaluate(cdp, expression) {
  const { result, exceptionDetails } = await cdp.send("Runtime.evaluate", {
    expression,
    awaitPromise: true,
    returnByValue: true,
  });
  if (exceptionDetails) throw new Error(`${expression}\n${exceptionDetails.text}`);
  return result.value;
}

async function waitFor(cdp, expression, timeoutMs) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    if (await evaluate(cdp, `Boolean(${expression})`)) return;
    await sleep(250);
  }
  throw new Error(`timed out waiting for: ${expression}`);
}

async function capture(cdp, shot) {
  await cdp.send("Emulation.setDeviceMetricsOverride", shot.viewport);
  await cdp.send("Emulation.setTouchEmulationEnabled", { enabled: shot.viewport.mobile });
  const loaded = cdp.once("Page.loadEventFired");
  await cdp.send("Page.navigate", { url: BASE_URL + shot.path });
  await loaded;
  await evaluate(cdp, "document.fonts.ready.then(() => true)");
  if (shot.before) {
    await waitFor(cdp, "document.readyState === 'complete'", 10_000);
    await sleep(800); // let React attach its handlers
    await evaluate(cdp, shot.before);
  }
  await waitFor(cdp, shot.ready, shot.timeoutMs ?? 20_000);
  if (shot.act) await evaluate(cdp, shot.act);
  await sleep(1500); // transitions and entrance motion settle
  const { data } = await cdp.send("Page.captureScreenshot", { format: "png" });
  const png = join(OUT_DIR, `${shot.name}.png`);
  writeFileSync(png, Buffer.from(data, "base64"));
  const sips = spawnSync("sips", ["-s", "format", "jpeg", "-s", "formatOptions", "82", png, "--out", png.replace(/\.png$/, ".jpg")]);
  if (sips.status === 0) {
    rmSync(png);
    console.log(`captured ${shot.name}.jpg`);
  } else {
    console.log(`captured ${shot.name}.png (sips not available, kept PNG)`);
  }
}

async function main() {
  const wanted = process.argv.slice(2);
  const shots = wanted.length ? SHOTS.filter((s) => wanted.includes(s.name)) : SHOTS;
  const profile = mkdtempSync(join(tmpdir(), "medgraph-shots-"));
  const chrome = spawn(
    CHROME,
    [
      "--headless=new",
      `--remote-debugging-port=${PORT}`,
      `--user-data-dir=${profile}`,
      "--hide-scrollbars",
      "--no-first-run",
      "--no-default-browser-check",
      "about:blank",
    ],
    { stdio: "ignore" },
  );
  try {
    let target;
    for (let i = 0; i < 40 && !target; i++) {
      await sleep(250);
      target = await fetch(`http://127.0.0.1:${PORT}/json/list`)
        .then((r) => r.json())
        .then((list) => list.find((t) => t.type === "page"))
        .catch(() => undefined);
    }
    if (!target) throw new Error("Chrome did not start; set CHROME_PATH");
    const cdp = await connect(target.webSocketDebuggerUrl);
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    for (const shot of shots) await capture(cdp, shot);
    cdp.close();
  } finally {
    const exited = new Promise((r) => chrome.once("exit", r));
    chrome.kill();
    await exited;
    rmSync(profile, { recursive: true, force: true });
  }
}

main().catch((err) => {
  console.error(err.message);
  process.exit(1);
});
