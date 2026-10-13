import type { ReactNode } from "react";

export function Disclosure({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="rounded-md border border-border bg-card px-3 py-2">
      <summary className="cursor-pointer rounded-sm py-1 font-medium focus-visible:outline-2 focus-visible:outline-offset-2">
        {title}
      </summary>
      <div className="pt-2">{children}</div>
    </details>
  );
}
