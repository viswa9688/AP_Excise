"use client";

import { ChevronRight, GitMerge, History, Undo2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { CaseTimeline, LinkedPeople, NamesOnRecord, PersonHero } from "@/components/person-dossier";
import { PeopleNav, PeopleNotices, ReasonList } from "@/components/people-shared";
import { Button } from "@/components/ui/button";
import { ApiError, getPerson, getPersonConnections, listPeople, postPeopleAction } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { formatWhen } from "@/lib/dates";
import type {
  PeopleList,
  PersonAppearance,
  PersonConnections,
  PersonDecision,
  PersonDetail,
} from "@/lib/people";

export function PersonScreen({ id }: { id: string }) {
  const { t } = useTranslation();
  const router = useRouter();
  const [person, setPerson] = useState<PersonDetail | null>(null);
  const [connections, setConnections] = useState<PersonConnections | null>(null);
  const [others, setOthers] = useState<PeopleList | null>(null);
  const [otherId, setOtherId] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    Promise.all([getPerson(token, id), listPeople(token, ""), getPersonConnections(token, id)])
      .then(([detail, list, links]) => {
        if (cancelled) {
          return;
        }
        setPerson(detail);
        setOthers(list);
        setConnections(links);
      })
      .catch(() => {
        if (!cancelled) {
          setError(t("people.failed"));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [id, t]);

  async function run(path: string, body?: Record<string, unknown>) {
    const token = readToken();
    if (!token) {
      return;
    }
    setError("");
    setMessage("");
    try {
      const result = await postPeopleAction(token, path, body);
      if (result.person_id && result.person_id !== id) {
        router.push(`/people/${result.person_id}`);
        return;
      }
      setPerson(await getPerson(token, id));
      setConnections(await getPersonConnections(token, id));
      setMessage(t("people.saved"));
    } catch (caught) {
      setError(caught instanceof ApiError ? t("people.failed") : t("people.failed"));
    }
  }

  if (!person) {
    return (
      <section>
        <h1 className="text-[1.75rem] leading-tight">{t("people.personTitle")}</h1>
        <p>{error || t("people.loading")}</p>
      </section>
    );
  }

  const choices = (others?.people ?? []).filter((item) => item.id !== person.id);

  return (
    <section className="flex flex-col gap-6">
      <PersonHero person={person} connections={connections} />
      <PeopleNav />
      <PeopleNotices status={person.status} showMachine={hasTeluguName(person.appearances)} />
      {message ? (
        <p
          tabIndex={-1}
          className="rounded-lg border border-success-edge bg-success px-3.5 py-2.5 text-sm font-medium text-success-foreground"
        >
          {message}
        </p>
      ) : null}
      {error ? (
        <p
          role="alert"
          className="rounded-lg border border-danger-edge bg-danger px-3.5 py-2.5 text-sm font-medium text-danger-foreground"
        >
          {error}
        </p>
      ) : null}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <CaseTimeline
          person={person}
          connections={connections}
          onSplit={(appearance) => void run(`/people/appearances/${appearance.id}/split`)}
        />
        <div className="flex flex-col gap-6">
          <NamesOnRecord connections={connections} />
          <LinkedPeople connections={connections} />
        </div>
      </div>
      {person.hidden_case_count > 0 ? (
        <p className="text-sm text-muted-foreground">
          {t("people.hidden", {
            count: person.hidden_case_count,
            districts: person.hidden_districts.join(", "),
          })}
        </p>
      ) : null}
      {person.appearances.length > 1 ? (
        <div className="surface flex flex-col gap-4 p-5">
          <h2 className="section-title">{t("people.why")}</h2>
          {person.link_reasons.length === 0 ? <p>{t("people.noReasons")}</p> : null}
          <ul className="flex list-none flex-col gap-3 p-0">
            {person.link_reasons.map((reason) => (
              <li
                key={`${reason.left_id}-${reason.right_id}`}
                className="surface-inset flex flex-col gap-3 p-4"
              >
                <p className="w-fit rounded-full bg-secondary px-3 py-1 text-sm font-semibold text-secondary-foreground">
                  {t("people.score", { score: reason.score })}
                </p>
                <ReasonList codes={reason.reasons_for} label={t("people.for")} tone="for" />
                <ReasonList
                  codes={reason.reasons_against}
                  label={t("people.against")}
                  tone="against"
                />
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {person.can_merge && choices.length > 0 ? (
        <form
          className="surface flex flex-col gap-3 p-5 sm:flex-row sm:items-end"
          onSubmit={(event) => {
            event.preventDefault();
            if (otherId) {
              void run(`/people/${person.id}/merge`, { other_person_id: otherId });
            }
          }}
        >
          <label className="flex flex-1 flex-col gap-1.5 text-sm font-semibold">
            {t("people.mergeChoose")}
            <select
              className="field"
              value={otherId}
              onChange={(event) => setOtherId(event.target.value)}
            >
              <option value="">{t("people.mergeChoose")}</option>
              {choices.map((choice) => (
                <option key={choice.id} value={choice.id}>
                  {choice.names.join(", ") || choice.id}
                </option>
              ))}
            </select>
          </label>
          <Button type="submit" className="h-11 min-h-11 gap-2 px-4" disabled={!otherId}>
            <GitMerge aria-hidden="true" />
            {t("people.merge")}
          </Button>
        </form>
      ) : null}
      {person.decisions.length > 0 ? (
        <details className="group surface p-5">
          <summary className="flex min-h-11 w-fit cursor-pointer list-none items-center gap-2 rounded-sm section-title focus-visible:outline-2 focus-visible:outline-offset-2 [&::-webkit-details-marker]:hidden">
            <History aria-hidden="true" className="size-5 text-muted-foreground" />
            {t("people.decisionHistory")}
            <ChevronRight
              aria-hidden="true"
              className="size-4 text-muted-foreground transition-transform group-open:rotate-90"
            />
          </summary>
          <ul className="mt-4 flex list-none flex-col gap-0 border-s-2 border-border p-0 ps-5">
            {person.decisions.map((decision) => (
              <li key={decision.id} className="relative pb-4 last:pb-0">
                <span
                  aria-hidden="true"
                  className="absolute -start-[1.6875rem] top-1.5 size-3 rounded-full border-2 border-card bg-primary"
                />
                <DecisionText decision={decision} />
                {decision.can_undo ? (
                  <Button
                    type="button"
                    variant="outline"
                    className="mt-2 h-11 min-h-11 gap-2 px-4"
                    onClick={() => run(`/people/decisions/${decision.id}/undo`)}
                  >
                    <Undo2 aria-hidden="true" />
                    {t("people.undo")}
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </section>
  );
}

function DecisionText({ decision }: { decision: PersonDecision }) {
  const { t, i18n } = useTranslation();
  const language = i18n.language.startsWith("te") ? "te" : "en";
  const kind = t(`people.decisionKinds.${decision.kind}`, { defaultValue: decision.kind });
  const left = sideLabel(decision.left, t);
  const right = decision.right ? sideLabel(decision.right, t) : "";
  const when = formatWhen(decision.created_at, language);
  return (
    <p>
      {right
        ? t("people.decisionBetween", { decision: kind, left, right })
        : t("people.decisionOne", { decision: kind, left })}{" "}
      {t("people.decisionMeta", { when, actor: decision.actor_name })}
    </p>
  );
}

function sideLabel(side: PersonDecision["left"], t: (key: string) => string): string {
  if (!side || side.hidden) {
    return t("people.otherDistrict");
  }
  return side.name || t("people.otherDistrict");
}

function hasTeluguName(appearances: PersonAppearance[]): boolean {
  const text = appearances
    .flatMap((appearance) => [
      ...(appearance.facts.names ?? []),
      ...(appearance.facts.aliases ?? []),
      appearance.facts.father ?? "",
    ])
    .join(" ");
  return /[\u0C00-\u0C7F]/.test(text);
}
