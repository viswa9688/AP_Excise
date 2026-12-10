"use client";

import { GitCompareArrows, ThumbsDown, ThumbsUp, Users } from "lucide-react";
import Link from "next/link";
import { useTranslation } from "react-i18next";

import { Notice } from "@/components/ui/notice";
import type { PeopleStatus } from "@/lib/people";

export function PeopleNotices({
  status,
  showMachine = true,
}: {
  status: PeopleStatus | null;
  showMachine?: boolean;
}) {
  const { t } = useTranslation();
  if (!status) {
    return null;
  }
  return (
    <div className="flex flex-col gap-2">
      {status.autolink ? null : <Notice>{t("people.autolinkOff")}</Notice>}
      {showMachine ? <Notice>{t("people.machine")}</Notice> : null}
      {status.include_unreviewed ? <Notice tone="warning">{t("people.unreviewed")}</Notice> : null}
      {showMachine && status.transliteration_notice ? (
        <Notice>{status.transliteration_notice}</Notice>
      ) : null}
    </div>
  );
}

export function ReasonList({
  codes,
  label,
  tone,
}: {
  codes: string[];
  label: string;
  tone?: "for" | "against";
}) {
  const { t } = useTranslation();
  if (codes.length === 0) {
    return null;
  }
  const Icon = tone === "against" ? ThumbsDown : ThumbsUp;
  const color =
    tone === "against"
      ? "text-danger-border"
      : tone === "for"
        ? "text-success-border"
        : "text-muted-foreground";
  return (
    <div className="flex flex-col gap-1.5">
      <h3 className="flex items-center gap-2 text-sm font-semibold">
        {tone ? <Icon aria-hidden="true" className={`size-4 ${color}`} /> : null}
        {label}
      </h3>
      <ul className="flex list-none flex-wrap gap-1.5 p-0">
        {codes.map((code) => (
          <li
            key={code}
            className="rounded-full border border-border bg-surface-raised px-2.5 py-0.5 text-sm"
          >
            {t(`people.reasons.${code}`, { defaultValue: code })}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function PeopleNav({ current }: { current?: "people" | "queue" }) {
  const { t } = useTranslation();
  const items = [
    { id: "people", href: "/people", label: t("people.title"), icon: Users },
    { id: "queue", href: "/people/queue", label: t("people.queueLink"), icon: GitCompareArrows },
  ];
  return (
    <nav aria-label={t("nav.people")}>
      <ul className="flex w-fit list-none flex-wrap gap-1 rounded-xl border border-border bg-muted p-1">
        {items.map(({ id, href, label, icon: Icon }) => {
          const selected = current === id;
          return (
            <li key={href}>
              <Link
                href={href}
                aria-current={selected ? "page" : undefined}
                className={`flex min-h-11 items-center gap-2 rounded-lg border px-3.5 text-sm font-semibold transition-colors ${
                  selected
                    ? "border-border bg-card text-primary shadow-[var(--shadow)]"
                    : "border-transparent text-muted-foreground hover:bg-card/60 hover:text-foreground"
                }`}
              >
                <Icon aria-hidden="true" className="size-4" />
                {label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
