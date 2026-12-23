import { Suspense } from "react";

import { Container } from "@/components/container";
import { Loading } from "@/components/status";
import { SearchResults } from "./search-results";

// Search params are request-time data (Cache Components), so read them under Suspense.
export default function SearchPage() {
  return (
    <Suspense fallback={<Container className="pt-20"><Loading what="search" /></Container>}>
      <SearchResults />
    </Suspense>
  );
}
