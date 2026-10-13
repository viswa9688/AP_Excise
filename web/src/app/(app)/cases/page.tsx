import { Suspense } from "react";

import { CaseBrowser } from "@/components/case-browser";

export default function CasesPage() {
  return (
    <Suspense>
      <CaseBrowser />
    </Suspense>
  );
}
