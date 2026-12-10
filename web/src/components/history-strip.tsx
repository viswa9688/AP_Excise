"use client";

import { CalendarDays, MapPin } from "lucide-react";
import Link from "next/link";
import { useTranslation } from "react-i18next";

import { Badge, type BadgeTone } from "@/components/ui/badge";
import type { PersonHistory } from "@/lib/graph";
import { formatRecorded } from "@/lib/dates";

const STATUS_TONE: Record<string, BadgeTone> = {
  open: "info",
  under_investigation: "warning",
  chargesheet_filed: "success",
  closed: "neutral",
};

export function HistoryStrip({ history }: { history: PersonHistory }) {
  const { t, i18n } = useTranslation();
  const language = i18n.language.startsWith("te") ? "te" : "en";
  const hiddenNames = history.hidden.districts
    .map((district) => (language === "te" ? district.name_te : district.name_en))
    .join(", ");
  return (
    <section className="flex flex-col gap-3" aria-labelledby="history-title">
      <h2 id="history-title" className="section-title">
        {t("people.history")}
      </h2>
      {history.cases.length === 0 ? <p>{t("graph.empty")}</p> : null}
      <ol className="relative flex list-none gap-3 overflow-x-auto p-0 pb-2">
        {history.cases.map((item) => (
          <li key={item.id} className="surface flex min-w-[13rem] flex-col gap-2 p-4">
            <p className="font-semibold">
              <Link href={`/cases/${item.id}`} className="underline">
                {item.fir_number}
              </Link>
            </p>
            <Badge tone={STATUS_TONE[item.status] ?? "neutral"}>
              {t(`cases.statuses.${item.status}`)}
            </Badge>
            <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
              <MapPin aria-hidden="true" className="size-3.5 shrink-0" />
              {language === "te" ? item.district_name_te : item.district_name_en}
            </p>
            <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
              <CalendarDays aria-hidden="true" className="size-3.5 shrink-0" />
              {item.offence_on ? formatRecorded(item.offence_on, language) : t("cases.noneYet")}
            </p>
          </li>
        ))}
      </ol>
      {history.hidden.count > 0 ? (
        <p className="text-sm text-muted-foreground">
          {t("graph.hidden", { count: history.hidden.count, districts: hiddenNames })}
        </p>
      ) : null}
    </section>
  );
}
