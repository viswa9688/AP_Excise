"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { PeopleNav, PeopleNotices } from "@/components/people-shared";
import { Button } from "@/components/ui/button";
import { ApiError, listPeople } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import type { PeopleList } from "@/lib/people";

export function PeopleBrowser() {
  const { t } = useTranslation();
  const [query, setQuery] = useState("");
  const [data, setData] = useState<PeopleList | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    listPeople(token, "")
      .then((result) => {
        if (!cancelled) {
          setData(result);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setError(t("people.failed"));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [t]);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const token = readToken();
    if (!token) {
      return;
    }
    setError("");
    try {
      setData(await listPeople(token, query.trim()));
    } catch (caught) {
      setError(caught instanceof ApiError ? t("people.failed") : t("people.failed"));
    }
  }

  const people = data?.people ?? [];
  return (
    <section className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold">{t("people.title")}</h1>
      <PeopleNav />
      <PeopleNotices status={data?.status ?? null} />
      <form className="flex flex-col gap-3 sm:flex-row sm:items-end" onSubmit={onSubmit}>
        <label className="flex flex-1 flex-col gap-1">
          {t("people.searchLabel")}
          <input
            className="h-11 min-h-11 rounded-md border border-border bg-background px-3"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <Button type="submit" className="h-11 min-h-11 px-4">
          {t("people.search")}
        </Button>
      </form>
      {error ? <p role="alert">{error}</p> : null}
      <p aria-live="polite">
        {data ? t("people.resultCount", { count: people.length }) : t("people.loading")}
      </p>
      {data && people.length === 0 ? (
        <p>{query.trim() ? t("people.empty") : t("people.none")}</p>
      ) : null}
      <ul className="flex list-none flex-col gap-3 p-0">
        {people.map((person) => (
          <li key={person.id} className="rounded-md border border-border p-3">
            <p className="font-semibold">{person.names.join(", ") || t("people.personTitle")}</p>
            <p>{t("people.cases", { count: person.case_count })}</p>
            {person.hidden_case_count > 0 ? (
              <p>
                {t("people.hidden", {
                  count: person.hidden_case_count,
                  districts: person.hidden_districts.join(", "),
                })}
              </p>
            ) : null}
            <p>
              <Link href={`/people/${person.id}`}>{t("people.open")}</Link>
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}
