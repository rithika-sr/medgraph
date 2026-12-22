import { Suspense } from "react";

import { Loading } from "@/components/status";
import { SearchResults } from "./search-results";

// Search params are request-time data (Cache Components), so read them under Suspense.
export default function SearchPage() {
  return (
    <Suspense fallback={<Loading what="search" />}>
      <SearchResults />
    </Suspense>
  );
}
