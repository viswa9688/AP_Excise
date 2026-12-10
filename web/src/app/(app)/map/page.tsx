import { Suspense } from "react";

import { CrimeMapScreen } from "@/components/crime-map";

export default function CrimeMapPage() {
  return (
    <Suspense>
      <CrimeMapScreen />
    </Suspense>
  );
}
