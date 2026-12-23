"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo } from "react";

import { Container } from "@/components/container";
import { EntityGraph } from "@/components/entity-graph";
import { GraphLegend } from "@/components/graph-legend";
import { Breadcrumbs, SectionHeading } from "@/components/page-header";
import { ErrorMessage, Loading, Notice } from "@/components/status";
import {
  ApiError,
  CLASS_NAMES,
  ENTITY_ID_PATTERN,
  getEntity,
  isClassName,
  listEntities,
  reason,
  type ClassName,
  type EntityDetail as EntityRecord,
  type Reasoning,
} from "@/lib/api";
import { CLASS_INFO } from "@/lib/classes";
import { labelMap, neighborsFrom } from "@/lib/graph";
import { humanize, parseTerm } from "@/lib/rdf";
import { useApi } from "@/lib/use-api";
import { Relationships } from "./relationships";
import { ReasoningView } from "./reasoning-view";

export function EntityDetail() {
  const params = useParams<{ class: string; id: string }>();
  const className = decodeURIComponent(params.class);
  const id = decodeURIComponent(params.id);
  const validClass = isClassName(className);
  const validId = ENTITY_ID_PATTERN.test(id);
  const valid = validClass && validId;

  // Both calls start together (two independent requests, two independent states).
  const entityRequest = useMemo(() => (valid ? () => getEntity(className, id) : null), [valid, className, id]);
  const reasonRequest = useMemo(() => (valid ? () => reason(className, id) : null), [valid, className, id]);
  const entity = useApi(entityRequest);
  const reasoning = useApi(reasonRequest);

  // Names for every record this page mentions, fetched once and shared by the graph and the proofs.
  const record = entity.status === "ok" ? entity.data : null;
  const facts = reasoning.status === "ok" ? reasoning.data : null;
  const labelClasses = useMemo(() => {
    if (!record) return "";
    const set = new Set<ClassName>(record.relationships.map((r) => r.class));
    set.add(record.entity.class);
    for (const fact of facts?.inferred ?? []) {
      for (const term of [fact.triple.s, fact.triple.o]) {
        const parsed = parseTerm(term);
        if (parsed.kind === "entity") set.add(parsed.className);
      }
    }
    return [...set].sort().join(",");
  }, [record, facts]);
  const labelsRequest = useMemo(
    () =>
      labelClasses
        ? () =>
            Promise.all(labelClasses.split(",").map((c) => listEntities(c as ClassName, 500))).then((lists) =>
              labelMap(lists.flat()),
            )
        : null,
    [labelClasses],
  );
  const labelsState = useApi(labelsRequest);

  // Links such as #reasoning-heading point below content that loads after the page;
  // scroll to the target once it exists.
  useEffect(() => {
    if (reasoning.status !== "ok") return;
    const target = window.location.hash.slice(1);
    if (target) document.getElementById(target)?.scrollIntoView();
  }, [reasoning.status]);
  const labels = labelsState.status === "ok" ? labelsState.data : undefined;

  if (!validClass) {
    return (
      <Container className="pt-20">
        <Notice title={`There is no record type called "${className}".`}>
          Known types: <span className="font-mono">{CLASS_NAMES.join(", ")}</span>.{" "}
          <Link href="/explore" className="text-ink underline underline-offset-4">Back to Explore</Link>
        </Notice>
      </Container>
    );
  }
  if (!validId) {
    return (
      <Container className="pt-20">
        <Notice title={`"${id}" is not a valid ID.`}>
          IDs look like <span className="font-mono">SYS-005</span> or <span className="font-mono">PART-0023</span>.{" "}
          <Link href={`/entities/${className}`} className="text-ink underline underline-offset-4">
            Browse {CLASS_INFO[className].title.toLowerCase()}
          </Link>
        </Notice>
      </Container>
    );
  }

  const notFound = (s: typeof entity | typeof reasoning) =>
    s.status === "error" && s.error instanceof ApiError && s.error.status === 404;
  if (notFound(entity)) {
    return (
      <Container className="pt-20">
        <Notice title={`${className} ${id} not found`}>
          There is no record with this ID.{" "}
          <Link href={`/entities/${className}`} className="text-ink underline underline-offset-4">
            Browse {CLASS_INFO[className].title.toLowerCase()}
          </Link>
        </Notice>
      </Container>
    );
  }

  return (
    <main>
      <Container>
        <div className="pt-14 sm:pt-20">
          <Breadcrumbs
            crumbs={[
              { label: "Explore", href: "/explore" },
              { label: CLASS_INFO[className].title, href: `/entities/${className}` },
              { label: id, mono: true },
            ]}
          />
          {SYNTHETIC_GUIDANCE[className] && (
            <p data-testid="synthetic-notice" className="mt-4 max-w-2xl text-[13px] leading-relaxed text-muted">
              Synthetic {SYNTHETIC_GUIDANCE[className]} written for a fictional demo dataset. It is not real service
              guidance and does not describe any real device.
            </p>
          )}
        </div>

        <section aria-labelledby="entity-heading" className="pb-16 pt-8">
          {entity.status === "loading" && <Loading what="record" />}
          {entity.status === "error" && <ErrorMessage title={`Could not load ${className} ${id}`} error={entity.error} />}
          {entity.status === "ok" && <EntityHeader record={entity.data} />}
        </section>

        <section aria-labelledby="relationships-heading" className="space-y-8">
          <SectionHeading
            id="relationships-heading"
            title="Connections"
            aside={
              <span className="text-[13px]">
                <GraphLegend />
              </span>
            }
          />
          {entity.status === "loading" && <Loading what="connections" />}
          {entity.status === "error" && <p className="text-sm text-muted">Unavailable, because the record failed to load.</p>}
          {entity.status === "ok" && (
            <Connections
              className={className}
              id={id}
              record={entity.data}
              reasoning={reasoning.status === "ok" ? reasoning.data : null}
              labels={labels}
            />
          )}
        </section>

        <section aria-labelledby="reasoning-heading" className="mt-24 space-y-8">
          <SectionHeading
            id="reasoning-heading"
            title="Reasoning"
            description="What the data states, and what the reasoner derives from it."
          />
          {reasoning.status === "loading" && <Loading what="reasoning" />}
          {reasoning.status === "error" &&
            (notFound(reasoning) ? (
              <Notice title="No knowledge-graph facts for this record." />
            ) : (
              <ErrorMessage title="Could not load reasoning" error={reasoning.error} />
            ))}
          {reasoning.status === "ok" && <ReasoningView key={reasoning.data.entity} reasoning={reasoning.data} labels={labels} />}
        </section>
      </Container>
    </main>
  );
}

/** Record types whose text reads like service guidance, and so carry a synthetic-content notice. */
const SYNTHETIC_GUIDANCE: Partial<Record<ClassName, string>> = {
  KnowledgeArticle: "knowledge article",
  ServiceProcedure: "service procedure",
};

const HIDDEN_KEYS = new Set(["id", "class"]);

function EntityHeader({ record }: { record: EntityRecord }) {
  const { id, class: className, ...fields } = record.entity;
  // Label: the first descriptive (non-ID) text field, e.g. model_name or name.
  const label = Object.entries(fields).find(
    ([key, value]) => !HIDDEN_KEYS.has(key) && !key.endsWith("_id") && typeof value === "string",
  )?.[1] as string | undefined;
  // The ID and the label are already the heading, so their columns are left out.
  const attributes = Object.entries(fields).filter(
    ([key, value]) => !HIDDEN_KEYS.has(key) && value !== id && !(label !== undefined && value === label),
  );
  return (
    <div className="space-y-12">
      <div className="space-y-4">
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
          <span>{isClassName(className) ? CLASS_INFO[className].singular : className}</span>
          <span aria-hidden className="text-line-strong">/</span>
          <span className="font-mono text-ink">{id}</span>
        </p>
        <h1 id="entity-heading" className="max-w-4xl text-[2.5rem] font-semibold leading-[1.05] tracking-[-0.035em] text-balance sm:text-6xl">
          {label ?? <span className="font-mono">{id}</span>}
        </h1>
      </div>
      {attributes.length > 0 && (
        <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,12rem),1fr))] gap-px overflow-hidden rounded-frame bg-line ring-1 ring-line">
          {attributes.map(([key, value]) => (
            <div key={key} className="bg-paper px-5 py-4">
              <dt className="text-xs text-muted">{humanize(key)}</dt>
              <dd className="mt-1.5 break-words text-[15px]">
                <AttributeValue name={key} value={value} />
              </dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}

/** IDs in attributes become links; long text stays readable; dates read as dates. */
function AttributeValue({ name, value }: { name: string; value: unknown }) {
  if (value === null || value === undefined || value === "") return <span className="text-faint">None</span>;
  const text = String(value);
  if (name.endsWith("_id") && ENTITY_ID_PATTERN.test(text)) return <span className="font-mono">{text}</span>;
  if (/^\d{4}-\d{2}-\d{2}(T|$)/.test(text)) {
    const date = new Date(text.length === 10 ? `${text}T00:00:00` : text);
    return (
      <time dateTime={text}>
        {date.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" })}
        {text.length > 10 && (
          <span className="text-muted"> {date.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" })}</span>
        )}
      </time>
    );
  }
  return <span className={text.length > 60 ? "text-sm leading-relaxed" : ""}>{text}</span>;
}

/** The record as a small graph, with names fetched for its neighbours, plus the full list. */
function Connections({
  className,
  id,
  record,
  reasoning,
  labels,
}: {
  className: ClassName;
  id: string;
  record: EntityRecord;
  reasoning: Reasoning | null;
  labels: ReadonlyMap<string, string> | undefined;
}) {
  const curie = reasoning?.entity ?? `id:${className}/${id}`;
  const neighbors = neighborsFrom(curie, record.relationships, reasoning?.inferred ?? [], labels);
  const label = Object.entries(record.entity).find(([key, value]) => !["id", "class"].includes(key) && !key.endsWith("_id") && typeof value === "string")?.[1] as
    | string
    | undefined;

  if (neighbors.length === 0) return <Notice title="No connected records." />;
  return (
    <div className="space-y-6">
      <div className="rounded-frame bg-mist px-2 py-8 sm:px-6 sm:py-10">
        <EntityGraph center={{ id, class: className, label: label && label.length <= 26 ? label : undefined }} neighbors={neighbors} />
      </div>
      <details className="group rounded-frame ring-1 ring-line">
        <summary className="flex cursor-pointer list-none items-center justify-between px-5 py-4 text-sm [&::-webkit-details-marker]:hidden">
          <span>
            All {record.relationships.length} stated {record.relationships.length === 1 ? "connection" : "connections"}
          </span>
          <span aria-hidden className="text-faint transition-transform duration-300 group-open:rotate-90">
            →
          </span>
        </summary>
        <div className="border-t border-line px-5 py-5">
          <Relationships relationships={record.relationships} />
        </div>
      </details>
    </div>
  );
}
