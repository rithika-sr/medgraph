import { Suspense } from "react";

import { Container } from "@/components/container";
import { Loading } from "@/components/status";
import { BrowseEntities } from "./browse-entities";

// Params are request-time data (Cache Components), so read them under Suspense.
export default function BrowsePage() {
  return (
    <Suspense fallback={<Container className="pt-20"><Loading what="entities" /></Container>}>
      <BrowseEntities />
    </Suspense>
  );
}
