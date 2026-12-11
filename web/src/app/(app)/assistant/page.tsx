import { Suspense } from "react";

import { LawAssistant } from "@/components/law-assistant";

export default function AssistantPage() {
  return (
    <Suspense>
      <LawAssistant />
    </Suspense>
  );
}
