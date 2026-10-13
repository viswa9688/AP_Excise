import type { ReactNode } from "react";

export function PageHeader({
  title,
  crumbs,
  actions,
  children,
}: {
  title: string;
  crumbs?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <header className="flex flex-col gap-3">
      {crumbs ? <p className="text-sm">{crumbs}</p> : null}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h1 className="min-w-0 text-2xl font-semibold leading-tight">{title}</h1>
        {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
      </div>
      {children}
    </header>
  );
}
