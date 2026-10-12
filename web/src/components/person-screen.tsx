"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { HistoryStrip } from "@/components/history-strip";
import { PeopleNav, PeopleNotices, ReasonList } from "@/components/people-shared";
import { Button } from "@/components/ui/button";
import { ApiError, getPerson, getPersonHistory, listPeople, postPeopleAction } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { formatWhen } from "@/lib/dates";
import type { PersonHistory } from "@/lib/graph";
import { formatPhone, formatVehicle } from "@/lib/identifiers";
import type { PeopleList, PersonAppearance, PersonDecision, PersonDetail } from "@/lib/people";

export function PersonScreen({ id }: { id: string }) {
  const { t } = useTranslation();
  const router = useRouter();
  const [person, setPerson] = useState<PersonDetail | null>(null);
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
    Promise.all([getPerson(token, id), listPeople(token, "")])
      .then(([detail, list]) => {
        if (cancelled) {
          return;
        }
        setPerson(detail);
        setOthers(list);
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
      setMessage(t("people.saved"));
    } catch (caught) {
      setError(caught instanceof ApiError ? t("people.failed") : t("people.failed"));
    }
  }

  if (!person) {
    return (
      <section>
        <h1 className="text-2xl font-semibold">{t("people.personTitle")}</h1>
        <p>{error || t("people.loading")}</p>
      </section>
    );
  }

  const names = new Set<string>();
  const phones = new Set<string>();
  const vehicles = new Set<string>();
  for (const appearance of person.appearances) {
    for (const name of appearance.facts.names ?? []) {
      names.add(name);
    }
    for (const name of appearance.facts.aliases ?? []) {
      names.add(name);
    }
    for (const phone of appearance.facts.phones ?? []) {
      phones.add(formatPhone(phone));
    }
    for (const vehicle of appearance.facts.vehicles ?? []) {
      vehicles.add(formatVehicle(vehicle));
    }
  }
  const choices = (others?.people ?? []).filter((item) => item.id !== person.id);

  return (
    <section className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold">{[...names].join(", ") || t("people.personTitle")}</h1>
      <p>
        <Link href={`/people/${id}/network`} className="underline">
          {t("people.network")}
        </Link>
      </p>
      <PersonHistory id={id} />
      <PeopleNav />
      <PeopleNotices status={person.status} showMachine={hasTeluguName(person.appearances)} />
      {message ? <p tabIndex={-1}>{message}</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      <h2 className="text-xl font-semibold">{t("people.names")}</h2>
      <ul className="list-disc ps-5">
        {[...names].map((name) => (
          <li key={name}>{name}</li>
        ))}
      </ul>
      <h2 className="text-xl font-semibold">{t("people.phones")}</h2>
      <ul className="list-disc ps-5">
        {[...phones].map((phone) => (
          <li key={phone}>{phone}</li>
        ))}
      </ul>
      <h2 className="text-xl font-semibold">{t("people.vehicles")}</h2>
      <ul className="list-disc ps-5">
        {[...vehicles].map((vehicle) => (
          <li key={vehicle}>{vehicle}</li>
        ))}
      </ul>
      <h2 className="text-xl font-semibold">
        {t("people.cases", { count: person.appearances.length })}
      </h2>
      <ul className="flex list-none flex-col gap-3 p-0">
        {person.appearances.map((appearance) => (
          <li key={appearance.id} className="rounded-md border border-border p-3">
            <p>{appearance.facts.names?.join(", ")}</p>
            {appearance.case_id && appearance.fir_number ? (
              <p>
                <Link href={`/cases/${appearance.case_id}`} className="underline">
                  {appearance.fir_number}
                </Link>
              </p>
            ) : null}
            <p>
              {appearance.district}
              {appearance.facts.father ? ` · ${appearance.facts.father}` : ""}
              {appearance.facts.age != null ? ` · ${appearance.facts.age}` : ""}
            </p>
            <p>
              <Link href={`/upload/${appearance.document_id}`}>{t("people.open")}</Link>
            </p>
            {person.appearances.length > 1 ? (
              <Button
                type="button"
                variant="outline"
                className="mt-2 h-11 min-h-11 px-4"
                onClick={() => run(`/people/appearances/${appearance.id}/split`)}
              >
                {t("people.split")}
              </Button>
            ) : null}
          </li>
        ))}
      </ul>
      {person.hidden_case_count > 0 ? (
        <p>
          {t("people.hidden", {
            count: person.hidden_case_count,
            districts: person.hidden_districts.join(", "),
          })}
        </p>
      ) : null}
      {person.appearances.length > 1 ? (
        <div className="flex flex-col gap-3">
          <h2 className="text-xl font-semibold">{t("people.why")}</h2>
          {person.link_reasons.length === 0 ? <p>{t("people.noReasons")}</p> : null}
          <ul className="flex list-none flex-col gap-3 p-0">
            {person.link_reasons.map((reason) => (
              <li key={`${reason.left_id}-${reason.right_id}`} className="flex flex-col gap-2">
                <p>{t("people.score", { score: reason.score })}</p>
                <ReasonList codes={reason.reasons_for} label={t("people.for")} />
                <ReasonList codes={reason.reasons_against} label={t("people.against")} />
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {person.can_merge && choices.length > 0 ? (
        <form
          className="flex flex-col gap-3 sm:flex-row sm:items-end"
          onSubmit={(event) => {
            event.preventDefault();
            if (otherId) {
              void run(`/people/${person.id}/merge`, { other_person_id: otherId });
            }
          }}
        >
          <label className="flex flex-col gap-1">
            {t("people.mergeChoose")}
            <select
              className="h-11 min-h-11 rounded-md border border-border bg-background px-3"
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
          <Button type="submit" className="h-11 min-h-11 px-4" disabled={!otherId}>
            {t("people.merge")}
          </Button>
        </form>
      ) : null}
      {person.decisions.length > 0 ? (
        <details>
          <summary className="w-fit cursor-pointer rounded-sm py-1 text-xl font-semibold underline focus-visible:outline-2 focus-visible:outline-offset-2">
            {t("people.decisionHistory")}
          </summary>
          <ul className="mt-3 flex list-none flex-col gap-3 p-0">
            {person.decisions.map((decision) => (
              <li key={decision.id}>
                <DecisionText decision={decision} />
                {decision.can_undo ? (
                  <Button
                    type="button"
                    variant="outline"
                    className="mt-2 h-11 min-h-11 px-4"
                    onClick={() => run(`/people/decisions/${decision.id}/undo`)}
                  >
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

function sideLabel(
  side: PersonDecision["left"],
  t: (key: string) => string,
): string {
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

function PersonHistory({ id }: { id: string }) {
  const [history, setHistory] = useState<PersonHistory | null>(null);
  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    getPersonHistory(token, id)
      .then((next) => {
        if (!cancelled) {
          setHistory(next);
        }
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [id]);
  if (!history) {
    return null;
  }
  return <HistoryStrip history={history} />;
}
