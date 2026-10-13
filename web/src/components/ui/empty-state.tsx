import type { ReactNode } from "react";

export function EmptyState({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-md border border-dashed border-border bg-card px-4 py-6 text-center">
      {children}
    </p>
  );
}
