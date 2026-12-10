"use client";

import { Briefcase, Network, ScanSearch, UserRound, Users } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import type { AskFollowUp } from "@/components/assistant-dossier";
import { Button } from "@/components/ui/button";
import { formatWhen } from "@/lib/dates";
import type { PeopleResult, PersonMatch } from "@/lib/library";

const SHOWN_CASES = 4;

export function PeopleAnswer({ result, onAsk }: { result: PeopleResult; onAsk: AskFollowUp }) {
  const { t } = useTranslation();
  const query = [result.name, result.place].filter(Boolean).join(", ");
  return (
    <article className="flex max-w-[95%] flex-col gap-3 rounded-2xl rounded-bl-sm border border-border bg-card p-4">
      <p className="flex items-start gap-2 font-semibold">
        <Users aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-primary" />
        {result.people.length
          ? t("assistant.people.found", { count: result.total, query })
          : t("assistant.people.none", { query })}
      </p>
      {result.total > result.people.length ? (
        <p className="text-xs text-muted-foreground">
          {t("assistant.people.more", { shown: result.people.length, total: result.total })}
        </p>
      ) : null}
      <ul className="flex flex-col gap-3">
        {result.people.map((person) => (
          <PersonCard key={person.id} person={person} onAsk={onAsk} />
        ))}
      </ul>
      <p className="text-xs text-muted-foreground">{t("assistant.people.privacy")}</p>
    </article>
  );
}

function PersonCard({ person, onAsk }: { person: PersonMatch; onAsk: AskFollowUp }) {
  const { t, i18n } = useTranslation();
  const [all, setAll] = useState(false);
  const cases = all ? person.cases : person.cases.slice(0, SHOWN_CASES);
  const details = [
    person.fathers[0] ? t("assistant.people.father", { name: person.fathers[0] }) : "",
    person.age ? t("assistant.people.age", { age: person.age }) : "",
  ].filter(Boolean);
  return (
    <li className="flex flex-col gap-3 rounded-xl border border-border bg-background p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 items-start gap-2">
          <span className="icon-tile size-9 shrink-0 rounded-full bg-secondary text-secondary-foreground">
            <UserRound aria-hidden="true" className="size-4" />
          </span>
          <div className="flex min-w-0 flex-col">
            <span className="font-semibold">{person.names.join(" / ")}</span>
            {person.addresses[0] ? (
              <span className="text-sm text-muted-foreground">{person.addresses.join("; ")}</span>
            ) : null}
            {details.length ? (
              <span className="text-xs text-muted-foreground">{details.join(" · ")}</span>
            ) : null}
          </div>
        </div>
        <span className="rounded-full bg-secondary px-2.5 py-1 text-xs font-semibold text-secondary-foreground">
          {t("assistant.people.cases", { count: person.case_count })}
        </span>
      </div>

      {person.hidden_case_count ? (
        <p className="text-xs text-muted-foreground">
          {t("assistant.people.hidden", { count: person.hidden_case_count })}
        </p>
      ) : null}

      <ol className="flex flex-col divide-y divide-border rounded-lg border border-border">
        {cases.map((item) => (
          <li
            key={item.document_id}
            className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 text-sm"
          >
            {item.case_id ? (
              <Link
                href={`/cases/${item.case_id}`}
                className="inline-flex min-h-11 items-center gap-1.5 font-medium text-primary hover:underline"
              >
                <Briefcase aria-hidden="true" className="size-3.5" />
                {t("assistant.people.crime", { number: item.fir_number ?? "—" })}
              </Link>
            ) : (
              <Link
                href={`/upload/${item.document_id}`}
                className="inline-flex min-h-11 items-center font-medium text-primary hover:underline"
              >
                {t("assistant.people.document")}
              </Link>
            )}
            <span className="text-muted-foreground">
              {[
                formatWhen(item.offence_on, i18n.language),
                item.nature_of_crime,
                item.station ?? item.district,
                item.status
                  ? t(`cases.statuses.${item.status}`, { defaultValue: item.status })
                  : "",
              ]
                .filter(Boolean)
                .join(" · ")}
            </span>
          </li>
        ))}
      </ol>
      {person.cases.length > SHOWN_CASES ? (
        <button
          type="button"
          onClick={() => setAll((value) => !value)}
          className="min-h-11 self-start text-sm font-medium text-primary hover:underline"
        >
          {all
            ? t("assistant.people.fewer")
            : t("assistant.people.allCases", { count: person.cases.length })}
        </button>
      ) : null}

      {person.co_accused.length ? (
        <div className="flex flex-col gap-1.5">
          <span className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
            {t("assistant.people.coAccused")}
          </span>
          <ul className="flex flex-wrap gap-1.5">
            {person.co_accused.map((other) => (
              <li key={other.id}>
                <Link
                  href={`/people/${other.id}`}
                  className="inline-flex min-h-11 items-center rounded-full border border-border px-3 text-sm hover:border-primary hover:text-primary"
                >
                  {other.name || t("assistant.people.unnamed")}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          onClick={() =>
            onAsk(`${t("assistant.people.analyse")} ${person.names[0] ?? ""}`.trim(), {
              personId: person.id,
              focus: "summary",
            })
          }
        >
          <ScanSearch aria-hidden="true" className="size-4" />
          {t("assistant.people.analyse")}
        </Button>
        <Button asChild variant="secondary">
          <Link href={`/people/${person.id}`}>
            <UserRound aria-hidden="true" className="size-4" />
            {t("assistant.people.profile")}
          </Link>
        </Button>
        <Button asChild variant="secondary">
          <Link href={`/people/${person.id}/network`}>
            <Network aria-hidden="true" className="size-4" />
            {t("assistant.people.network")}
          </Link>
        </Button>
      </div>
    </li>
  );
}
