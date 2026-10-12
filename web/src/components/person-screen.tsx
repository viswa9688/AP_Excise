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
import type { PersonHistory } from "@/lib/graph";
import type { PeopleList, PersonDetail } from "@/lib/people";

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
      phones.add(phone);
    }
    for (const vehicle of appearance.facts.vehicles ?? []) {
      vehicles.add(vehicle);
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
      <PeopleNotices status={person.status} />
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
      <h2 className="text-xl font-semibold">{t("people.decision")}</h2>
      <ul className="flex list-none flex-col gap-2 p-0">
        {person.decisions.map((decision) => (
          <li key={decision.id}>
            <span>
              {decision.kind}
              {decision.score != null ? ` · ${t("people.score", { score: decision.score })}` : ""}
            </span>
            {decision.can_undo ? (
              <Button
                type="button"
                variant="outline"
                className="ms-3 h-11 min-h-11 px-4"
                onClick={() => run(`/people/decisions/${decision.id}/undo`)}
              >
                {t("people.undo")}
              </Button>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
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
