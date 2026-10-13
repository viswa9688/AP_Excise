import {
  CircleAlert,
  CircleCheck,
  CircleDot,
  Info,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";

const tones = {
  neutral: "border-border bg-card text-foreground",
  info: "border-info-border bg-info text-info-foreground",
  success: "border-success-border bg-success text-success-foreground",
  warning: "border-warning-border bg-warning text-warning-foreground",
  danger: "border-danger-border bg-danger text-danger-foreground",
} as const;

const icons: Record<keyof typeof tones, LucideIcon> = {
  neutral: CircleDot,
  info: Info,
  success: CircleCheck,
  warning: CircleAlert,
  danger: CircleAlert,
};

const marks: Record<keyof typeof tones, string> = {
  neutral: "var(--border)",
  info: "var(--info-border)",
  success: "var(--success-border)",
  warning: "var(--warning-border)",
  danger: "var(--danger-border)",
};

export function Badge({
  tone,
  children,
}: {
  tone: keyof typeof tones;
  children: ReactNode;
}) {
  const Icon = icons[tone];
  return (
    <span
      className={`inline-flex max-w-full items-center gap-1 rounded-md border px-2 py-1 text-sm leading-snug ${tones[tone]}`}
    >
      <Icon aria-hidden="true" className="size-4 shrink-0" style={{ color: marks[tone] }} />
      <span className="min-w-0">{children}</span>
    </span>
  );
}
