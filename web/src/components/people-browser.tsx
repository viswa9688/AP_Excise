"use client";

import { ChevronRight, EyeOff, Search, Users } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { PeopleNav, PeopleNotices } from "@/components/people-shared";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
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
    <section className="flex flex-col gap-6">
      <PageHeader title={t("people.title")} icon={Users}>
        <PeopleNav current="people" />
      </PageHeader>
      <PeopleNotices status={data?.status ?? null} />
      <form
        className="surface flex flex-col gap-3 p-5 sm:flex-row sm:items-end"
        onSubmit={onSubmit}
      >
        <label className="flex flex-1 flex-col gap-1.5 text-sm font-semibold">
          {t("people.searchLabel")}
          <input
            className="field"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <Button type="submit" className="h-11 min-h-11 gap-2 px-5">
          <Search aria-hidden="true" />
          {t("people.search")}
        </Button>
      </form>
      {error ? (
        <p
          role="alert"
          className="rounded-lg border border-danger-edge bg-danger px-3.5 py-2.5 text-sm font-medium text-danger-foreground"
        >
          {error}
        </p>
      ) : null}
      <p aria-live="polite" className="text-sm font-medium text-muted-foreground">
        {data ? t("people.resultCount", { count: people.length }) : t("people.loading")}
      </p>
      {data && people.length === 0 ? (
        <EmptyState icon={Users}>{query.trim() ? t("people.empty") : t("people.none")}</EmptyState>
      ) : null}
      <ul className="grid list-none gap-4 p-0 sm:grid-cols-2 lg:grid-cols-3">
        {people.map((person) => {
          const name = person.names.join(", ") || t("people.personTitle");
          return (
            <li key={person.id} className="surface flex flex-col gap-4 p-5">
              <div className="flex items-start gap-3">
                <span
                  aria-hidden="true"
                  className="flex size-11 shrink-0 items-center justify-center rounded-full bg-secondary text-base font-bold text-secondary-foreground"
                >
                  {initials(name)}
                </span>
                <div className="flex min-w-0 flex-col gap-0.5">
                  <p className="font-semibold break-words">{name}</p>
                  <p className="text-sm text-muted-foreground">
                    {t("people.cases", { count: person.case_count })}
                  </p>
                </div>
              </div>
              {person.hidden_case_count > 0 ? (
                <p className="flex items-start gap-2 text-sm text-muted-foreground">
                  <EyeOff aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
                  <span>
                    {t("people.hidden", {
                      count: person.hidden_case_count,
                      districts: person.hidden_districts.join(", "),
                    })}
                  </span>
                </p>
              ) : null}
              <Link
                href={`/people/${person.id}`}
                className="group mt-auto inline-flex min-h-11 items-center justify-between gap-2 rounded-lg border border-border bg-surface-raised px-3.5 text-sm font-semibold text-primary transition-colors hover:border-primary/40 hover:bg-secondary"
              >
                {t("people.open")}
                <ChevronRight
                  aria-hidden="true"
                  className="size-4 transition-transform group-hover:translate-x-0.5"
                />
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function initials(name: string): string {
  return name
    .split(/[\s,]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}
