"use client";

import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { PeopleNav, PeopleNotices, ReasonList } from "@/components/people-shared";
import { Button } from "@/components/ui/button";
import { listPeopleQueue, postPeopleAction } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { formatPhone, formatVehicle } from "@/lib/identifiers";
import type { QueueItem, QueueList, QueueSide } from "@/lib/people";

function Side({ side }: { side: QueueSide }) {
  const { t } = useTranslation();
  if (side.hidden) {
    return (
      <div className="flex-1 rounded-md border border-border p-3">
        <p>{t("people.hidden", { count: 1, districts: side.district })}</p>
      </div>
    );
  }
  const facts = side.facts ?? {};
  return (
    <div className="flex-1 rounded-md border border-border p-3">
      <h3 className="text-base font-semibold">{facts.names?.join(", ")}</h3>
      <p>{side.district}</p>
      {facts.father ? <p>{facts.father}</p> : null}
      {facts.age != null ? <p>{facts.age}</p> : null}
      {(facts.phones ?? []).map((phone) => (
        <p key={phone}>{formatPhone(phone)}</p>
      ))}
      {(facts.vehicles ?? []).map((vehicle) => (
        <p key={vehicle}>{formatVehicle(vehicle)}</p>
      ))}
      {facts.address ? <p>{facts.address}</p> : null}
      {side.accused_path ? <p>{side.accused_path}</p> : null}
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
    <section className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold">{t("people.queueTitle")}</h1>
      <PeopleNav />
      <PeopleNotices status={data?.status ?? null} />
      {message ? <p tabIndex={-1}>{message}</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      <p aria-live="polite">
        {data ? t("people.resultCount", { count: items.length }) : t("people.loading")}
      </p>
      {data && items.length === 0 ? <p>{t("people.queueEmpty")}</p> : null}
      <ul className="flex list-none flex-col gap-6 p-0">
        {items.map((item) => (
          <li key={item.id} className="flex flex-col gap-3 rounded-md border border-border p-3">
            <p>{t("people.score", { score: item.score ?? 0 })}</p>
            <div className="flex flex-col gap-3 md:flex-row">
              <Side side={item.left} />
              <Side side={item.right} />
            </div>
            <ReasonList codes={item.reasons_for} label={t("people.for")} />
            <ReasonList codes={item.reasons_against} label={t("people.against")} />
            {item.can_decide ? (
              <div className="flex flex-col gap-2 sm:flex-row">
                <Button
                  type="button"
                  className="h-11 min-h-11 px-4"
                  onClick={() => act(item, "confirm")}
                >
                  {t("people.confirm")}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  className="h-11 min-h-11 px-4"
                  onClick={() => act(item, "reject")}
                >
                  {t("people.reject")}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  className="h-11 min-h-11 px-4"
                  onClick={() => act(item, "later")}
                >
                  {t("people.later")}
                </Button>
              </div>
            ) : (
              <p>{t("people.cannotDecide")}</p>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
