"use client";

import Link from "next/link";
import { useTranslation } from "react-i18next";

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
      {status.autolink ? null : <p>{t("people.autolinkOff")}</p>}
      {showMachine ? <p>{t("people.machine")}</p> : null}
      {status.include_unreviewed ? <p>{t("people.unreviewed")}</p> : null}
      {showMachine && status.transliteration_notice ? <p>{status.transliteration_notice}</p> : null}
    </div>
  );
}

export function ReasonList({ codes, label }: { codes: string[]; label: string }) {
  const { t } = useTranslation();
  if (codes.length === 0) {
    return null;
  }
  return (
    <div>
      <h3 className="text-base font-semibold">{label}</h3>
      <ul className="list-disc ps-5">
        {codes.map((code) => (
          <li key={code}>{t(`people.reasons.${code}`, { defaultValue: code })}</li>
        ))}
      </ul>
    </div>
  );
}

export function PeopleNav() {
  const { t } = useTranslation();
  return (
    <p>
      <Link href="/people">{t("people.title")}</Link>
      {" · "}
      <Link href="/people/queue">{t("people.queueLink")}</Link>
    </p>
  );
}
