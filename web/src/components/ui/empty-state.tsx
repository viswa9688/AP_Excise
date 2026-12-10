import { Inbox, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

export function EmptyState({
  children,
  icon: Icon = Inbox,
}: {
  children: ReactNode;
  icon?: LucideIcon;
}) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-input/60 bg-surface-raised px-4 py-8 text-center text-muted-foreground">
      <span className="icon-tile bg-muted text-muted-foreground">
        <Icon aria-hidden="true" className="size-5" />
      </span>
      <p className="max-w-prose">{children}</p>
    </div>
  );
}
