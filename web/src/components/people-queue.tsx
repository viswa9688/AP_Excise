"use client";

import { Check, Clock, EyeOff, GitCompareArrows, MapPin, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { PeopleNav, PeopleNotices, ReasonList } from "@/components/people-shared";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { listPeopleQueue, postPeopleAction } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { formatPhone, formatVehicle } from "@/lib/identifiers";
import type { QueueItem, QueueList, QueueSide } from "@/lib/people";

function Side({ side }: { side: QueueSide }) {
  const { t } = useTranslation();
  if (side.hidden) {
    return (
      <div className="surface-inset flex flex-1 items-start gap-2 p-4 text-muted-foreground">
        <EyeOff aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
        <p>{t("people.hidden", { count: 1, districts: side.district })}</p>
      </div>
    );
  }
  const facts = side.facts ?? {};
  const details = [
    facts.father,
    facts.age != null ? String(facts.age) : null,
    ...(facts.phones ?? []).map((phone) => formatPhone(phone)),
    ...(facts.vehicles ?? []).map((vehicle) => formatVehicle(vehicle)),
    facts.address,
    side.accused_path,
  ].filter((item): item is string => Boolean(item));
  return (
    <div className="surface-inset flex flex-1 flex-col gap-2 p-4">
      <h3 className="text-base font-semibold">{facts.names?.join(", ")}</h3>
      <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
        <MapPin aria-hidden="true" className="size-3.5" />
        {side.district}
      </p>
      <ul className="flex list-none flex-col gap-1 border-t border-border p-0 pt-2 text-sm">
        {details.map((item, index) => (
          <li key={`${item}-${index}`}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

export function PeopleQueue() {
  const { t } = useTranslation();
  const [data, setData] = useState<QueueList | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    listPeopleQueue(token)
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

  async function act(item: QueueItem, action: "confirm" | "reject" | "later") {
    const token = readToken();
    if (!token) {
      return;
    }
    setError("");
    setMessage("");
    try {
      await postPeopleAction(token, `/people/queue/${item.id}/${action}`);
      setData(await listPeopleQueue(token));
      setMessage(t("people.saved"));
    } catch {
      setError(t("people.failed"));
    }
  }

  const items = data?.items ?? [];
  return (
    <section className="flex flex-col gap-6">
      <PageHeader title={t("people.queueTitle")} icon={GitCompareArrows}>
        <PeopleNav current="queue" />
      </PageHeader>
      <PeopleNotices status={data?.status ?? null} />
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
      <p aria-live="polite" className="text-sm font-medium text-muted-foreground">
        {data ? t("people.resultCount", { count: items.length }) : t("people.loading")}
      </p>
      {data && items.length === 0 ? (
        <EmptyState icon={GitCompareArrows}>{t("people.queueEmpty")}</EmptyState>
      ) : null}
      <ul className="flex list-none flex-col gap-5 p-0">
        {items.map((item) => {
          return (
            <li key={item.id} className="surface flex flex-col gap-4 p-5">
              <p className="w-fit rounded-full bg-secondary px-3 py-1 text-sm font-semibold text-secondary-foreground">
                {t("people.score", { score: item.score ?? 0 })}
              </p>
              <div className="relative flex flex-col gap-3 md:flex-row">
                <Side side={item.left} />
                <span
                  aria-hidden="true"
                  className="z-10 flex size-9 shrink-0 items-center justify-center self-center rounded-full border border-border bg-card text-xs font-bold text-muted-foreground shadow-[var(--shadow)] md:absolute md:start-1/2 md:top-1/2 md:-translate-x-1/2 md:-translate-y-1/2 rtl:md:translate-x-1/2"
                >
                  vs
                </span>
                <Side side={item.right} />
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <ReasonList codes={item.reasons_for} label={t("people.for")} tone="for" />
                <ReasonList
                  codes={item.reasons_against}
                  label={t("people.against")}
                  tone="against"
                />
              </div>
              {item.can_decide ? (
                <div className="flex flex-col gap-2 border-t border-border pt-4 sm:flex-row">
                  <Button
                    type="button"
                    className="h-11 min-h-11 gap-2 px-4"
                    onClick={() => act(item, "confirm")}
                  >
                    <Check aria-hidden="true" />
                    {t("people.confirm")}
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    className="h-11 min-h-11 gap-2 px-4"
                    onClick={() => act(item, "reject")}
                  >
                    <X aria-hidden="true" />
                    {t("people.reject")}
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    className="h-11 min-h-11 gap-2 px-4"
                    onClick={() => act(item, "later")}
                  >
                    <Clock aria-hidden="true" />
                    {t("people.later")}
                  </Button>
                </div>
              ) : (
                <p className="text-sm text-muted-foreground">{t("people.cannotDecide")}</p>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
