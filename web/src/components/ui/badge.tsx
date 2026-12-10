import { CircleAlert, CircleCheck, CircleDot, Info, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

const tones = {
  neutral: "border-border bg-muted text-foreground",
  info: "border-info-edge bg-info text-info-foreground",
  success: "border-success-edge bg-success text-success-foreground",
  warning: "border-warning-edge bg-warning text-warning-foreground",
  danger: "border-danger-edge bg-danger text-danger-foreground",
} as const;

const icons: Record<keyof typeof tones, LucideIcon> = {
  neutral: CircleDot,
  info: Info,
  success: CircleCheck,
  warning: CircleAlert,
  danger: CircleAlert,
};

const marks: Record<keyof typeof tones, string> = {
  neutral: "var(--muted-foreground)",
  info: "var(--info-border)",
  success: "var(--success-border)",
  warning: "var(--warning-border)",
  danger: "var(--danger-border)",
};

export type BadgeTone = keyof typeof tones;

export function Badge({ tone, children }: { tone: BadgeTone; children: ReactNode }) {
  const Icon = icons[tone];
  return (
    <span
      className={`inline-flex w-fit max-w-full items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[0.8125rem] font-medium leading-snug ${tones[tone]}`}
    >
      <Icon aria-hidden="true" className="size-3.5 shrink-0" style={{ color: marks[tone] }} />
      <span className="min-w-0">{children}</span>
    </span>
  );
}
