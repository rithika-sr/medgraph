"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useMemo } from "react";

import { Breadcrumbs, SectionHeading } from "@/components/page-header";
import { ErrorMessage, Loading, Notice } from "@/components/status";
import {
  ApiError,
  CLASS_NAMES,
  ENTITY_ID_PATTERN,
  getEntity,
  isClassName,
  reason,
  type EntityDetail as EntityRecord,
} from "@/lib/api";
import { CLASS_INFO } from "@/lib/classes";
import { humanize } from "@/lib/rdf";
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

  if (!validClass) {
    return (
      <Notice title={`Unknown entity type "${className}"`}>
        Known types: <span className="font-mono">{CLASS_NAMES.join(", ")}</span>. <Link href="/explore" className="underline">Back to Explore</Link>
      </Notice>
    );
  }
  if (!validId) {
    return (
      <Notice title={`"${id}" is not a valid entity ID`}>
        IDs look like <span className="font-mono">SYS-005</span> or <span className="font-mono">PART-0023</span>.{" "}
        <Link href={`/entities/${className}`} className="underline">Browse {className}</Link>
      </Notice>
    );
  }

  const notFound = (s: typeof entity | typeof reasoning) =>
    s.status === "error" && s.error instanceof ApiError && s.error.status === 404;
  if (notFound(entity)) {
    return (
      <Notice title={`${className} ${id} not found`}>
        There is no entity with this ID. <Link href={`/entities/${className}`} className="underline">Browse {className}</Link>
      </Notice>
    );
  }

  return (
    <main className="space-y-8">
      <Breadcrumbs
        crumbs={[
          { label: "Explore", href: "/explore" },
          { label: CLASS_INFO[className].title, href: `/entities/${className}` },
          { label: id, mono: true },
        ]}
      />

      <section aria-labelledby="entity-heading">
        {entity.status === "loading" && <Loading what="entity" />}
        {entity.status === "error" && <ErrorMessage title={`Could not load ${className} ${id}`} error={entity.error} />}
        {entity.status === "ok" && <EntityHeader record={entity.data} />}
      </section>

      <section aria-labelledby="relationships-heading" className="space-y-3">
        <SectionHeading
          id="relationships-heading"
          title="Relationships"
          description="Entities directly linked to this one in the source tables, grouped by relationship and direction."
        />
        {entity.status === "loading" && <Loading what="relationships" />}
        {entity.status === "error" && <p className="text-sm text-neutral-500">Unavailable (entity failed to load).</p>}
        {entity.status === "ok" && <Relationships relationships={entity.data.relationships} />}
      </section>

      <section aria-labelledby="reasoning-heading" className="space-y-3">
        <SectionHeading
          id="reasoning-heading"
          title="Reasoning"
          description="What the knowledge graph states about this entity, and what the reasoner derives from it. Open any inferred fact to see its proof."
        />
        {reasoning.status === "loading" && <Loading what="reasoning" />}
        {reasoning.status === "error" &&
          (notFound(reasoning) ? (
            <Notice title="No knowledge-graph facts for this entity." />
          ) : (
            <ErrorMessage title="Could not load reasoning" error={reasoning.error} />
          ))}
        {reasoning.status === "ok" && <ReasoningView key={reasoning.data.entity} reasoning={reasoning.data} />}
      </section>
    </main>
  );
}

const HIDDEN_KEYS = new Set(["id", "class"]);

function EntityHeader({ record }: { record: EntityRecord }) {
  const { id, class: className, ...fields } = record.entity;
  const attributes = Object.entries(fields).filter(([key]) => !HIDDEN_KEYS.has(key));
  // Label: the first descriptive (non-ID) text field, e.g. model_name or name.
  const label = attributes.find(([key, value]) => !key.endsWith("_id") && typeof value === "string")?.[1] as
    | string
    | undefined;
  return (
    <div className="space-y-4">
      <div>
        <p className="font-mono text-xs uppercase tracking-[0.14em] text-accent-700 dark:text-accent-300">{className}</p>
        <h1 id="entity-heading" className="mt-1 flex flex-wrap items-baseline gap-x-3 text-3xl font-semibold tracking-tight">
          <span className="font-mono">{id}</span>
          {label && <span className="font-normal text-neutral-700 dark:text-neutral-300">{label}</span>}
        </h1>
      </div>
      {attributes.length > 0 && (
        <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-1.5 rounded-lg border border-neutral-200 bg-white px-4 py-3 text-sm dark:border-neutral-800 dark:bg-neutral-950">
          {attributes.map(([key, value]) => (
            <div key={key} className="contents">
              <dt className="text-neutral-500">{humanize(key)}</dt>
              <dd className="font-mono break-all">{value === null || value === undefined ? "—" : String(value)}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}
