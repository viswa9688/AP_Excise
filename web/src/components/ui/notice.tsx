import { CircleAlert, Info, TriangleAlert, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

const tones = {
  info: "border-info-border bg-info text-info-foreground",
  warning: "border-warning-border bg-warning text-warning-foreground",
  error: "border-danger-border bg-danger text-danger-foreground",
} as const;

const icons: Record<keyof typeof tones, LucideIcon> = {
  info: Info,
  warning: TriangleAlert,
  error: CircleAlert,
};

const marks: Record<keyof typeof tones, string> = {
  info: "var(--info-border)",
  warning: "var(--warning-border)",
  error: "var(--danger-border)",
};

export function Notice({
  tone = "info",
  children,
}: {
  tone?: keyof typeof tones;
  children: ReactNode;
}) {
  const Icon = icons[tone];
  return (
    <p className={`flex gap-2 rounded-md border px-3 py-2 text-sm leading-snug ${tones[tone]}`}>
      <Icon aria-hidden="true" className="mt-0.5 size-4 shrink-0" style={{ color: marks[tone] }} />
      <span className="min-w-0">{children}</span>
    </p>
  );
}
