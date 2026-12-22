import { Suspense } from "react";

import { Loading } from "@/components/status";
import { EntityDetail } from "./entity-detail";

// Params are request-time data (Cache Components), so read them under Suspense.
export default function EntityPage() {
  return (
    <Suspense fallback={<Loading what="entity" />}>
      <EntityDetail />
    </Suspense>
  );
}
