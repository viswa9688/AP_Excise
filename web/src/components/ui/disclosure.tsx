import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";

export function Disclosure({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="group surface px-4 py-2">
      <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 rounded-sm py-1 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 [&::-webkit-details-marker]:hidden">
        <ChevronRight
          aria-hidden="true"
          className="size-4 shrink-0 text-muted-foreground transition-transform duration-150 group-open:rotate-90"
        />
        {title}
      </summary>
      <div className="pt-2 pb-2">{children}</div>
    </details>
  );
}
