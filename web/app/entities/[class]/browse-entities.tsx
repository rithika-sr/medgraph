"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useMemo } from "react";

import { Container } from "@/components/container";
import { EntityRows } from "@/components/entity-rows";
import { PageHeader } from "@/components/page-header";
import { ErrorMessage, Loading, Notice } from "@/components/status";
import { CLASS_NAMES, isClassName, listEntities } from "@/lib/api";
import { CLASS_INFO } from "@/lib/classes";
import { useApi } from "@/lib/use-api";

const LIMIT = 200;

export function BrowseEntities() {
  const params = useParams<{ class: string }>();
  const className = decodeURIComponent(params.class);
  const valid = isClassName(className);
  const request = useMemo(() => (valid ? () => listEntities(className, LIMIT) : null), [valid, className]);
  const state = useApi(request);

  if (!valid) {
    return (
      <Container className="pt-20">
        <Notice title={`There is no record type called "${className}".`}>
          Known types: <span className="font-mono">{CLASS_NAMES.join(", ")}</span>.{" "}
          <Link href="/explore" className="text-ink underline underline-offset-4">Back to Explore</Link>
        </Notice>
      </Container>
    );
  }

  const count = state.status === "ok" ? state.data.length : null;
  return (
    <main>
      <Container>
        <PageHeader
          crumbs={[{ label: "Explore", href: "/explore" }, { label: CLASS_INFO[className].title }]}
          title={CLASS_INFO[className].title}
          description={`${CLASS_INFO[className].blurb}.`}
          aside={
            count !== null && (
              <p className="text-sm text-muted">
                <span className="text-ink tabular-nums">{count}</span> {count === 1 ? "record" : "records"}
                {count === LIMIT && ` (first ${LIMIT})`}
              </p>
            )
          }
        />

        {state.status === "loading" && <Loading what={CLASS_INFO[className].title.toLowerCase()} />}
        {state.status === "error" && <ErrorMessage title={`Could not load ${CLASS_INFO[className].title.toLowerCase()}`} error={state.error} />}
        {state.status === "ok" && state.data.length === 0 && <Notice title="No records of this type." />}
        {state.status === "ok" && state.data.length > 0 && <EntityRows rows={state.data} testId="entity-list" />}
      </Container>
    </main>
  );
}
