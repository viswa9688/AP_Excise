"use client";

import Link from "next/link";
import { useTranslation } from "react-i18next";

import type { PersonHistory } from "@/lib/graph";
import { formatRecorded } from "@/lib/dates";

export function HistoryStrip({ history }: { history: PersonHistory }) {
  const { t, i18n } = useTranslation();
  const language = i18n.language.startsWith("te") ? "te" : "en";
  const hiddenNames = history.hidden.districts
    .map((district) => (language === "te" ? district.name_te : district.name_en))
    .join(", ");
  return (
    <section className="flex flex-col gap-3" aria-labelledby="history-title">
      <h2 id="history-title" className="text-xl font-semibold">
        {t("people.history")}
      </h2>
      {history.cases.length === 0 ? <p>{t("graph.empty")}</p> : null}
      <ol className="flex list-none flex-col gap-3 p-0">
        {history.cases.map((item) => (
          <li key={item.id} className="rounded-md border border-border p-3">
            <p>
              <Link href={`/cases/${item.id}`} className="underline">
                {item.fir_number}
              </Link>
            </p>
            <p>{language === "te" ? item.district_name_te : item.district_name_en}</p>
            <p>{t(`cases.statuses.${item.status}`)}</p>
            <p>{item.offence_on ? formatRecorded(item.offence_on, language) : t("cases.noneYet")}</p>
          </li>
        ))}
      </ol>
      {history.hidden.count > 0 ? (
        <p>{t("graph.hidden", { count: history.hidden.count, districts: hiddenNames })}</p>
      ) : null}
    </section>
  );
}
