import { Suspense } from "react";

import { Loading } from "@/components/status";
import { BrowseEntities } from "./browse-entities";

// Params are request-time data (Cache Components), so read them under Suspense.
export default function BrowsePage() {
  return (
    <Suspense fallback={<Loading what="entities" />}>
      <BrowseEntities />
    </Suspense>
  );
}
