import { Suspense } from "react";

import { Container } from "@/components/container";
import { Loading } from "@/components/status";
import { EntityDetail } from "./entity-detail";

// Params are request-time data (Cache Components), so read them under Suspense.
export default function EntityPage() {
  return (
    <Suspense fallback={<Container className="pt-20"><Loading what="entity" /></Container>}>
      <EntityDetail />
    </Suspense>
  );
}
