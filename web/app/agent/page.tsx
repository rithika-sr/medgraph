"use client";

// Single-turn agent screen: one question in; the answer rendered from verified claims,
// the claims that were withheld and why, the evidence, and the tool trace out.
import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";

import { Container } from "@/components/container";
import { LinkedIds } from "@/components/linked-ids";
import { ErrorMessage, Loading } from "@/components/status";
import {
  ApiError,
  ask,
  DATA_MODE,
  readiness,
  recordedAgentExamples,
  type AgentAnswer,
  type Citation,
  type ClaimResult,
  type ClaimStatus,
  type RecordedAgentRun,
  type ResponseStatus,
} from "@/lib/api";
import { SITE } from "@/lib/site";
import { useApi } from "@/lib/use-api";
import { TraceView } from "./trace-view";

const EXAMPLES = ["What does PART-0004 depend on?", "Is FSE-001 a Person?", "Tell me about SYS-999"];
const MAX_LENGTH = 500;

type State =
  | { status: "idle" }
  | { status: "loading"; question: string }
  | { status: "ok"; question: string; result: AgentAnswer }
  | { status: "error"; question: string; error: unknown };

export default function AgentPage() {
  return DATA_MODE === "static" ? <RecordedAgent /> : <LiveAgent />;
}

function Shell({ children }: { children: ReactNode }) {
  return (
    <main>
      <Container>
        <div className="mx-auto max-w-3xl">
          <header className="pb-12 pt-14 text-center sm:pt-24">
            <h1 className="text-[2.5rem] font-semibold leading-[1.05] tracking-[-0.035em] sm:text-6xl">Ask the graph.</h1>
            <p className="mx-auto mt-5 max-w-xl text-lg leading-relaxed text-muted text-pretty">
              Clear questions are answered straight from the graph. Others go to a local model that calls six
              read-only tools and proposes claims. Code checks every claim against the tool results and the dataset;
              only checked claims are shown, with their evidence. Every call is listed.
            </p>
          </header>
          {children}
        </div>
      </Container>
    </main>
  );
}

const MODEL_NOTE = {
  checking: "Direct queries answer in under a second. Other questions use a local model and take a few seconds.",
  reachable: "Direct queries answer in under a second. Other questions use the local model and take a few seconds.",
  unreachable:
    "The local model is not reachable right now, so only direct queries can be answered. Other questions return an error until it is running.",
} as const;

/** Says up front whether model-assisted questions can run, from GET /ready's agent_runtime. */
function ModelAvailability() {
  const ready = useApi(readiness); // a module-level function, so the request is stable
  const status = ready.status === "ok" ? ready.data.agent_runtime?.status : undefined;
  const key = status === "reachable" ? "reachable" : status === "unreachable" ? "unreachable" : "checking";
  return (
    <p data-testid="model-availability" data-model={key} className="text-center text-sm text-muted">
      {MODEL_NOTE[key]}
    </p>
  );
}

function LiveAgent() {
  const [input, setInput] = useState("");
  // A question handed over from another page (?q=) is filled in, never sent on its own.
  useEffect(() => {
    const handed = new URLSearchParams(window.location.search).get("q");
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read once from the URL after hydration
    if (handed) setInput(handed.slice(0, MAX_LENGTH));
  }, []);
  const [state, setState] = useState<State>({ status: "idle" });
  const requestId = useRef(0);
  const busy = state.status === "loading";

  async function submit(raw: string) {
    const question = raw.trim();
    if (!question || busy) return;
    const id = ++requestId.current; // ignore any response that is no longer the latest
    setState({ status: "loading", question });
    try {
      const result = await ask(question);
      if (id === requestId.current) setState({ status: "ok", question, result });
    } catch (error) {
      if (id === requestId.current) setState({ status: "error", question, error });
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submit(input);
  }

  return (
    <Shell>
      <form onSubmit={onSubmit} className="relative">
        <input
          name="question"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          maxLength={MAX_LENGTH}
          placeholder="What does PART-0004 depend on?"
          aria-label="Question for the agent"
          className="h-16 w-full rounded-control border border-line bg-paper pl-6 pr-20 text-[17px] shadow-[0_1px_2px_rgba(0,0,0,0.04)] outline-none transition placeholder:text-faint focus:border-line-strong focus:shadow-[0_0_0_4px_rgba(11,12,12,0.05)]"
        />
        <button
          type="submit"
          disabled={busy || !input.trim()}
          aria-label={busy ? "Asking" : "Ask"}
          className="absolute right-2.5 top-1/2 flex h-11 w-11 -translate-y-1/2 items-center justify-center rounded-control bg-ink text-paper transition hover:bg-ink/85 disabled:cursor-not-allowed disabled:bg-line-strong"
        >
          {busy ? (
            <span aria-hidden className="h-1.5 w-1.5 animate-pulse rounded-full bg-paper" />
          ) : (
            <svg aria-hidden viewBox="0 0 20 20" className="h-[18px] w-[18px]" fill="none" stroke="currentColor" strokeWidth="1.8">
              <path d="M10 15V5M5.5 9.5L10 5l4.5 4.5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          )}
        </button>
      </form>
      <Examples
        label="Try"
        questions={EXAMPLES}
        disabled={busy}
        onPick={(example) => {
          setInput(example);
          void submit(example);
        }}
      />

      <section data-testid="agent-result" data-state={state.status} aria-live="polite" className="mt-16">
        {state.status === "idle" && <ModelAvailability />}
        {state.status !== "idle" && <AskedQuestion question={state.question} />}
        {state.status === "loading" && (
          <p data-testid="thinking" className="mt-8 flex items-center gap-2.5 text-[15px] text-muted">
            <span aria-hidden className="h-2 w-2 animate-pulse rounded-full bg-ink/50" />
            Looking it up
          </p>
        )}
        {state.status === "error" && (
          <div className="mt-8">
            <AgentError error={state.error} />
          </div>
        )}
        {state.status === "ok" && <AgentResult result={state.result} />}
      </section>
    </Shell>
  );
}

/** Static mode: no live agent. Shows the notice and real runs recorded from the local stack. */
function RecordedAgent() {
  const request = useMemo(() => recordedAgentExamples, []);
  const examples = useApi(request);
  const [selected, setSelected] = useState<RecordedAgentRun | null>(null);

  return (
    <Shell>
      <div data-testid="static-agent-notice" className="rounded-panel border border-line px-5 py-4 text-[14px] leading-relaxed">
        <p className="font-medium">The live agent is not running in this hosted demo.</p>
        <p className="mt-1 text-muted">
          It runs locally against a local model. Below are recorded runs of example questions. They are not live calls.
          {SITE.repoUrl && (
            <>
              {" "}
              <a href={SITE.repoUrl} className="text-ink underline decoration-line-strong underline-offset-4 hover:decoration-ink">
                Run it yourself
              </a>
              .
            </>
          )}
        </p>
      </div>

      {examples.status === "loading" && (
        <div className="mt-8">
          <Loading what="recorded runs" />
        </div>
      )}
      {examples.status === "error" && (
        <div className="mt-8">
          <ErrorMessage title="Could not load the recorded runs." error={examples.error} />
        </div>
      )}
      {examples.status === "ok" && (
        <>
          <Examples
            label="Recorded"
            questions={examples.data.runs.map((r) => r.question)}
            selected={(selected ?? examples.data.runs[0])?.question}
            onPick={(q) => setSelected(examples.data.runs.find((r) => r.question === q) ?? null)}
          />
          <RecordedRun
            run={selected ?? examples.data.runs[0]}
            model={examples.data.model}
            recordedOn={examples.data.recorded_on}
            datasetVersion={examples.data.dataset.version}
          />
        </>
      )}
    </Shell>
  );
}

function RecordedRun({
  run,
  model,
  recordedOn,
  datasetVersion,
}: {
  run: RecordedAgentRun | undefined;
  model: string;
  recordedOn: string;
  datasetVersion: string;
}) {
  return (
    <section data-testid="agent-result" data-state={run ? "recorded" : "idle"} aria-live="polite" className="mt-14">
      {run && (
        <>
          <AskedQuestion question={run.question} />
          <p data-testid="recorded-label" className="mt-3 text-xs text-faint">
            Recorded example run · not a live call ·{" "}
            {run.result.route.kind === "model" ? `model-assisted (${model})` : "fixed graph route, no model"} ·{" "}
            {recordedOn} · synthetic dataset {datasetVersion} ·
            checked by {run.result.verification_summary.verifier}
          </p>
          <AgentResult result={run.result} />
        </>
      )}
    </section>
  );
}

function Examples({
  label,
  questions,
  onPick,
  disabled = false,
  selected,
}: {
  label: string;
  questions: string[];
  onPick: (question: string) => void;
  disabled?: boolean;
  selected?: string;
}) {
  return (
    <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
      <span className="mr-1 text-[13px] text-faint">{label}</span>
      {questions.map((q) => (
        <button
          key={q}
          type="button"
          data-testid="example-chip"
          disabled={disabled}
          aria-pressed={selected === undefined ? undefined : selected === q}
          onClick={() => onPick(q)}
          className="rounded-md px-3.5 py-1.5 text-[13px] text-muted ring-1 ring-line transition hover:text-ink hover:ring-line-strong disabled:cursor-not-allowed disabled:opacity-50 aria-pressed:bg-ink aria-pressed:text-paper aria-pressed:ring-ink"
        >
          {q}
        </button>
      ))}
    </div>
  );
}

function AskedQuestion({ question }: { question: string }) {
  return (
    <div className="border-b border-line pb-5">
      <p className="text-[12px] text-faint">Question</p>
      <p data-testid="asked-question" className="mt-1 text-lg tracking-[-0.01em]">
        {question}
      </p>
    </div>
  );
}

const RESPONSE_TEXT: Record<ResponseStatus, string> = {
  answered: "Answered from verified claims.",
  partially_answered: "Partly answered. Only verified claims are shown; the notes below say what is missing.",
  not_found: "Not found in the dataset.",
  insufficient_evidence: "Not enough verified evidence to answer.",
  clarification_needed: "More than one entity matches: clarification needed.",
  out_of_scope: "Outside what the dataset covers.",
  verification_failed: "The model's answer could not be verified, so it is not shown.",
};

/** The status line. A partial answer with nothing withheld is partial because the dataset lacks part of it. */
function statusText(result: AgentAnswer): string {
  if (result.response_status === "partially_answered" && result.verification_summary.withheld === 0) {
    return "Partly answered: part of what was asked is not in the dataset.";
  }
  return RESPONSE_TEXT[result.response_status];
}

const CLAIM_TEXT: Record<ClaimStatus, string> = {
  supported: "verified",
  contradicted: "contradicted by the evidence",
  insufficient_evidence: "not enough evidence (may still be true)",
  invalid_reference: "invalid reference",
  ambiguous: "ambiguous reference",
  stale_evidence: "evidence from another dataset version",
  unsupported_claim_type: "claim type cannot be checked",
  verification_error: "check failed",
};

function AgentResult({ result }: { result: AgentAnswer }) {
  // Clarification options (O1, O2, ...) are checked too, but they are named in the answer, not listed as facts.
  const verified = result.claims.filter((c) => c.status === "supported" && c.claim.claim_id.startsWith("C"));
  const withheld = result.claims.filter((c) => c.status !== "supported");
  const citations = new Map(result.citations.map((c) => [c.evidence_id, c]));
  const { supported, proposed } = result.verification_summary;
  return (
    <div className="mt-6 space-y-10">
      <div>
        <p className="text-[12px] text-faint">Answer</p>
        <p data-testid="agent-answer" className="mt-1 whitespace-pre-wrap text-2xl leading-[1.45] tracking-[-0.015em] sm:text-[26px]">
          <LinkedIds text={result.answer} />
        </p>
        <p data-testid="response-status" data-status={result.response_status} className="mt-5 text-[13px] text-muted">
          {statusText(result)}{" "}
          <span data-testid="claim-count" className="text-faint">
            {supported} of {proposed} proposed {proposed === 1 ? "claim" : "claims"} verified
            {result.route.kind === "model" ? " · " : ""}
          </span>
          {result.route.kind === "model" && (
            <span data-testid="agent-steps" className="text-faint">
              {result.steps} {result.steps === 1 ? "step" : "steps"}
            </span>
          )}
        </p>
        <RouteLine result={result} />
        <Coverage result={result} />
      </div>

      {verified.length > 0 && (
        <section data-testid="verified-claims">
          <h2 className="text-[12px] text-faint">Verified facts and their evidence</h2>
          <ol className="mt-3 space-y-4">
            {verified.map((c) => (
              <VerifiedClaim key={c.claim.claim_id} result={c} citations={citations} />
            ))}
          </ol>
        </section>
      )}

      {withheld.length > 0 && (
        <section data-testid="withheld-claims">
          <h2 className="text-[12px] text-faint">Proposed by the model, not shown as fact</h2>
          <ul className="mt-3 space-y-3">
            {withheld.map((c) => (
              <li key={c.claim.claim_id} data-testid="withheld-claim" data-status={c.status} className="text-[14px] leading-relaxed">
                <span className="font-mono text-[12.5px] text-muted">{describeClaim(c)}</span>
                <span className="block text-[13px]">
                  <span className="font-medium">{CLAIM_TEXT[c.status]}</span>
                  <span className="text-muted">: {c.reason}</span>
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {result.limitations.length > 0 && (
        <section data-testid="limitations">
          <h2 className="text-[12px] text-faint">Limits of this check</h2>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-[13px] text-muted">
            {result.limitations
              .filter((note) => !note.startsWith("Withheld"))
              .map((note) => (
                <li key={note}>{note}</li>
              ))}
          </ul>
        </section>
      )}

      <TraceView trace={result.trace} />
    </div>
  );
}

/** One line: a direct verified query, or a model-assisted answer. */
function RouteLine({ result }: { result: AgentAnswer }) {
  const direct = result.route.kind === "deterministic";
  return (
    <p data-testid="route" data-route={result.route.kind} data-route-name={result.route.name} className="mt-2 text-[13px] text-muted">
      <span
        className={`mr-2 inline-block rounded-md px-2 py-0.5 text-[11.5px] font-medium ${
          direct ? "bg-accent-50 text-accent-700" : "bg-mist text-ink"
        }`}
      >
        {direct ? "Direct query" : "Model-assisted"}
      </span>
      {direct
        ? `Answered from the graph without a model call (${result.route.reason}).`
        : `A local model chose the tools and proposed the claims; ${result.execution.model_calls} model ${
            result.execution.model_calls === 1 ? "call" : "calls"
          }.`}
    </p>
  );
}

/** What part of the question the verified claims cover. Shown only when it is not simply complete. */
function Coverage({ result }: { result: AgentAnswer }) {
  const missing = result.completeness?.missing ?? [];
  const unavailable = result.completeness?.unavailable ?? [];
  const unresolved = (result.question?.references ?? []).filter((r) => r.status === "unresolved");
  const offQuestion = result.relevance.off_question.length;
  const notes: string[] = [];
  if (result.completeness?.status === "partial" && missing.length) notes.push(`Not answered: ${missing.join(", ")}.`);
  for (const note of unavailable) notes.push(`Not in the dataset: ${note}.`);
  for (const r of unresolved) notes.push(`"${r.text}" matches nothing in the dataset; it was not replaced with a similar name.`);
  if (offQuestion) {
    notes.push(`${offQuestion} verified ${offQuestion === 1 ? "fact was" : "facts were"} off the question and ${
      offQuestion === 1 ? "is" : "are"
    } not shown in the answer.`);
  }
  if (!notes.length) return null;
  return (
    <ul data-testid="coverage" className="mt-2 space-y-0.5 text-[13px] text-muted">
      {notes.map((n) => (
        <li key={n}>{n}</li>
      ))}
    </ul>
  );
}

function VerifiedClaim({ result, citations }: { result: ClaimResult; citations: Map<string, Citation> }) {
  const evidence = result.evidence_used.map((id) => citations.get(id)).filter((c): c is Citation => Boolean(c));
  return (
    <li data-testid="verified-claim" className="border-l-2 border-line pl-4">
      <p className="text-[15px] leading-relaxed">
        <LinkedIds text={result.rendered ?? ""} />
      </p>
      <ul className="mt-1.5 space-y-0.5 text-[12.5px] text-muted">
        {evidence.map((e) => (
          <li key={e.evidence_id} data-testid="claim-evidence">
            <span className="font-mono">{e.evidence_id}</span> from {e.tool} ({e.tool_call_id}):{" "}
            <span className="font-mono">{e.summary}</span>
          </li>
        ))}
        {result.proof && (
          <li data-testid="claim-proof">
            Proof: rule {result.proof.rule} from{" "}
            <span className="font-mono">{result.proof.premises.map((p) => p.join(" ")).join("; ")}</span>
          </li>
        )}
        {result.evidence_provenance === "resolved_by_verifier" && <li>Evidence located by the checker, not cited by the model.</li>}
      </ul>
    </li>
  );
}

function describeClaim(result: ClaimResult): string {
  const c = result.claim;
  const object = c.object === null || c.object === undefined ? "" : ` ${JSON.stringify(c.object)}`;
  return `${c.claim_type}: ${c.subject}${c.predicate ? ` ${c.predicate}` : ""}${object}`;
}

function AgentError({ error }: { error: unknown }) {
  let title = "Something went wrong.";
  let detail = error instanceof Error ? error.message : String(error);
  if (error instanceof ApiError) {
    detail = error.detail;
    if (error.status === 503) title = "The agent is unavailable. Is Ollama running locally?";
    else if (error.status === 504) title = "The model took too long. Try again.";
    else if (error.status === 422) title = "That question was not accepted (1 to 500 characters).";
    else if (error.status === 0) title = "Cannot reach the MedGraph backend. Is it running on :8000?";
    else title = `The agent request failed (HTTP ${error.status}).`;
  }
  return (
    <div role="alert" data-testid="agent-error" className="rounded-frame border border-red-200 bg-red-50/60 px-5 py-4 text-sm">
      <p className="font-medium text-red-900">{title}</p>
      <p className="mt-1 break-words font-mono text-xs text-red-800/80">{detail}</p>
    </div>
  );
}
