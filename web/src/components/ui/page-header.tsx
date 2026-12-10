import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

export function PageHeader({
  title,
  crumbs,
  actions,
  description,
  icon: Icon,
  children,
}: {
  title: string;
  crumbs?: ReactNode;
  actions?: ReactNode;
  description?: ReactNode;
  icon?: LucideIcon;
  children?: ReactNode;
}) {
  return (
    <header className="flex flex-col gap-3">
      {crumbs ? <p className="text-sm text-muted-foreground">{crumbs}</p> : null}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 items-start gap-3">
          {Icon ? (
            <span className="icon-tile mt-0.5 bg-secondary text-secondary-foreground">
              <Icon aria-hidden="true" className="size-5" />
            </span>
          ) : null}
          <div className="flex min-w-0 flex-col gap-1">
            <h1 className="min-w-0 text-[1.75rem] leading-tight">{title}</h1>
            {description ? (
              <p className="max-w-prose text-muted-foreground">{description}</p>
            ) : null}
          </div>
        </div>
        {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
      </div>
      {children}
    </header>
  );
}
