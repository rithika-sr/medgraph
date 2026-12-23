"use client";

// Single-turn agent screen: one question in, one grounded answer + tool trace out.
import { useMemo, useRef, useState, type FormEvent } from "react";

import { PageHeader } from "@/components/page-header";
import { ErrorMessage, Loading, Notice } from "@/components/status";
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

const DESCRIPTION =
  "Ask about sites, systems, parts, incidents or engineers. The agent answers only from read-only tools and shows every call it made. If a draft cites an entity no tool returned, it is withheld.";

export default function AgentPage() {
  return DATA_MODE === "static" ? <RecordedAgent /> : <LiveAgent />;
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
    <main className="space-y-6">
      <PageHeader
        eyebrow="Grounded agent"
        title="Ask the agent"
        description={DESCRIPTION}
      />

      <section className="space-y-3 rounded-lg border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-950">
        <form onSubmit={onSubmit} className="flex w-full max-w-2xl gap-2">
          <input
            name="question"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            maxLength={MAX_LENGTH}
            placeholder="e.g. What does PART-0004 depend on?"
            aria-label="Question for the agent"
            className="min-w-0 flex-1 rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm outline-none focus:border-accent-500 dark:border-neutral-700 dark:bg-neutral-900"
          />
          <button
            type="submit"
            disabled={busy || !input.trim()}
            className="rounded-md bg-accent-700 px-4 py-2 text-sm font-medium text-white hover:bg-accent-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-accent-300 dark:text-accent-950 dark:hover:bg-accent-200"
          >
            {busy ? "Asking…" : "Ask"}
          </button>
        </form>
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-neutral-500">Try:</span>
          {EXAMPLES.map((example) => (
            <button
              key={example}
              type="button"
              data-testid="example-chip"
              disabled={busy}
              onClick={() => {
                setInput(example);
                void submit(example);
              }}
              className="rounded-full border border-neutral-300 px-3 py-1 text-xs hover:border-neutral-500 hover:bg-neutral-50 disabled:cursor-not-allowed disabled:opacity-50 dark:border-neutral-700 dark:hover:bg-neutral-900"
            >
              {example}
            </button>
          ))}
        </div>
      </section>

      <section data-testid="agent-result" data-state={state.status} aria-live="polite" className="space-y-4">
        {state.status === "idle" && (
          <p className="text-sm text-neutral-500">
            Ask a question or pick an example above. Answers come from a local model and can take a few seconds.
          </p>
        )}
        {state.status !== "idle" && <AskedQuestion question={state.question} />}
        {state.status === "loading" && (
          <p data-testid="thinking" className="flex items-center gap-2 text-sm text-neutral-600 dark:text-neutral-400">
            <span aria-hidden className="h-2 w-2 animate-pulse rounded-full bg-accent-500" />
            Thinking… (the local model can take a few seconds)
          </p>
        )}
        {state.status === "error" && <AgentError error={state.error} />}
        {state.status === "ok" && <AgentResult result={state.result} />}
      </section>
    </main>
  );
}

/** Static mode: no live agent. Shows the notice and real runs recorded from the local stack. */
function RecordedAgent() {
  const request = useMemo(() => recordedAgentExamples, []);
  const examples = useApi(request);
  const [selected, setSelected] = useState<RecordedAgentRun | null>(null);

  return (
    <main className="space-y-6">
      <PageHeader eyebrow="Grounded agent" title="Ask the agent" description={DESCRIPTION} />

      <div data-testid="static-agent-notice">
        <Notice title="The live agent is not running in this hosted demo.">
          <p>
            The live agent runs locally against a local model; this hosted demo shows the explorer and reasoning.
            {SITE.repoUrl ? (
              <>
                {" "}See the{" "}
                <a href={SITE.repoUrl} className="text-accent-700 hover:underline dark:text-accent-400">repo</a>{" "}
                to run the agent.
              </>
            ) : (
              " See the repo to run the agent."
            )}
          </p>
          <p className="mt-2">Below are recorded runs of the three example questions. They are not live calls.</p>
        </Notice>
      </div>

      {examples.status === "loading" && <Loading what="recorded runs" />}
      {examples.status === "error" && <ErrorMessage title="Could not load the recorded runs." error={examples.error} />}
      {examples.status === "ok" && (
        <>
          <section className="space-y-3 rounded-lg border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-950">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs text-neutral-500">View a recorded run:</span>
              {examples.data.runs.map((run) => (
                <button
                  key={run.question}
                  type="button"
                  data-testid="example-chip"
                  aria-pressed={selected?.question === run.question}
                  onClick={() => setSelected(run)}
                  className="rounded-full border border-neutral-300 px-3 py-1 text-xs hover:border-neutral-500 hover:bg-neutral-50 aria-pressed:border-accent-500 dark:border-neutral-700 dark:hover:bg-neutral-900"
                >
                  {run.question}
                </button>
              ))}
            </div>
          </section>

          <section data-testid="agent-result" data-state={selected ? "recorded" : "idle"} aria-live="polite" className="space-y-4">
            {selected === null ? (
              <p className="text-sm text-neutral-500">Pick a question above to see how the agent answered it.</p>
            ) : (
              <>
                <AskedQuestion question={selected.question} />
                <p
                  data-testid="recorded-label"
                  className="inline-block rounded-full bg-neutral-100 px-2.5 py-0.5 text-xs font-medium text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300"
                >
                  Recorded example run · not a live call · {examples.data.model} · {examples.data.recorded_on}
                </p>
                <AgentResult result={selected.result} />
              </>
            )}
          </section>
        </>
      )}
    </main>
  );
}

function AskedQuestion({ question }: { question: string }) {
  return (
    <div>
      <p className="text-xs font-medium uppercase tracking-wide text-neutral-500">Question</p>
      <p data-testid="asked-question" className="mt-0.5">{question}</p>
    </div>
  );
}

function AgentResult({ result }: { result: AgentAnswer }) {
  return (
    <div className="space-y-4">
      <div>
        <p className="text-xs font-medium uppercase tracking-wide text-neutral-500">Answer</p>
        <p data-testid="agent-answer" className="mt-1 whitespace-pre-wrap text-lg leading-relaxed">
          {result.answer}
        </p>
        <div className="mt-2 flex items-center gap-3 text-xs">
          <span
            data-testid="grounded-badge"
            data-grounded={result.grounded}
            title={
              result.grounded
                ? "Every entity ID in the answer appears in a tool result."
                : "The draft named IDs no tool returned, so it was withheld."
            }
            className={`rounded-full px-2 py-0.5 font-medium ${
              result.grounded
                ? "bg-green-100 text-green-800 dark:bg-green-950 dark:text-green-400"
                : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-400"
            }`}
          >
            {result.grounded ? "grounded" : "ungrounded"}
          </span>
          <span data-testid="agent-steps" className="font-mono text-neutral-500">steps: {result.steps}</span>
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
    if (error.status === 503) title = "The agent is unavailable — is Ollama running locally?";
    else if (error.status === 504) title = "The model took too long; try again.";
    else if (error.status === 422) title = "That question was not accepted (1–500 characters).";
    else if (error.status === 0) title = "Cannot reach the MedGraph backend — is it running on :8000?";
    else title = `The agent request failed (HTTP ${error.status}).`;
  }
  return (
    <div
      role="alert"
      data-testid="agent-error"
      className="rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-400"
    >
      <p className="font-medium">{title}</p>
      <p className="mt-1 break-words font-mono text-xs">{detail}</p>
    </div>
  );
}
