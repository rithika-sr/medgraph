"use client";

// Single-turn agent screen: one question in, one grounded answer + tool trace out.
import { useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";

import { Container } from "@/components/container";
import { LinkedIds } from "@/components/linked-ids";
import { ErrorMessage, Loading } from "@/components/status";
import { ApiError, ask, DATA_MODE, recordedAgentExamples, type AgentAnswer, type RecordedAgentRun } from "@/lib/api";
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
              The agent answers through five read-only tools. Every record it names must come from a tool result, and
              every call it makes is shown.
            </p>
          </header>
          {children}
        </div>
      </Container>
    </main>
  );
}

function LiveAgent() {
  const [input, setInput] = useState("");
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
        {state.status === "idle" && (
          <p className="text-center text-sm text-muted">Answers come from a local model and take a few seconds.</p>
        )}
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
            Recorded example run · not a live call · {model} · {recordedOn} · synthetic dataset {datasetVersion}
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

function AgentResult({ result }: { result: AgentAnswer }) {
  return (
    <div className="mt-6 space-y-10">
      <div>
        <p className="text-[12px] text-faint">Answer</p>
        <p data-testid="agent-answer" className="mt-1 whitespace-pre-wrap text-2xl leading-[1.45] tracking-[-0.015em] sm:text-[26px]">
          <LinkedIds text={result.answer} />
        </p>
        <div className="mt-5 flex items-center gap-4 text-[13px]">
          <span
            data-testid="grounded-badge"
            data-grounded={result.grounded}
            title={
              result.grounded
                ? "Every entity ID in the answer appears in a tool result."
                : "The draft named IDs no tool returned, so it was withheld."
            }
            className={`flex items-center gap-1.5 font-medium ${result.grounded ? "text-ink" : "text-amber-800"}`}
          >
            {result.grounded ? (
              <svg aria-hidden viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M3 8.5l3 3 7-7" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            ) : (
              <span aria-hidden>!</span>
            )}
            {result.grounded ? "grounded" : "ungrounded"}
          </span>
          <span className="text-muted">
            {result.grounded ? "Every record it names came from a tool." : "The draft named records no tool returned."}
          </span>
          <span data-testid="agent-steps" className="text-faint">
            {result.steps} {result.steps === 1 ? "step" : "steps"}
          </span>
        </div>
      </div>
      <TraceView trace={result.trace} />
    </div>
  );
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
