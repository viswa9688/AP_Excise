"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, getDashboard, type DashboardView } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { formatWhen } from "@/lib/documents";

const STATUSES = ["open", "under_investigation", "chargesheet_filed", "closed"] as const;

export function DashboardScreen() {
  const { t, i18n } = useTranslation();
  const [view, setView] = useState<DashboardView | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    getDashboard(token)
      .then((next) => {
        if (!cancelled) {
          setView(next);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(caught instanceof ApiError ? caught.code : "request_failed");
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <section className="flex flex-col gap-6">
      <PageHeader title={t("dashboard.title")} />
      {error ? <p role="alert">{t("cases.failed")}</p> : null}
      {!view && !error ? <Skeleton label={t("common.loading")} /> : null}
      {view ? (
        <>
          <div className="grid gap-4 md:grid-cols-3">
            <CountCard
              title={t("dashboard.waiting")}
              count={view.waiting_review}
              href="/upload"
              empty={t("dashboard.waitingEmpty")}
              openLabel={t("dashboard.openList")}
            />
            <article className="flex flex-col gap-2 rounded-md border border-border bg-card p-4 shadow-[var(--shadow)]">
              <h2 className="text-lg font-semibold">{t("dashboard.cases")}</h2>
              {STATUSES.every((status) => (view.cases_by_status[status] ?? 0) === 0) ? (
                <EmptyState>{t("dashboard.casesEmpty")}</EmptyState>
              ) : (
                <ul className="flex list-none flex-col gap-2 p-0">
                  {STATUSES.map((status) => (
                    <li key={status}>
                      <Link href={`/cases?status=${status}`} className="underline">
                        {t(`cases.statuses.${status}`)}: {view.cases_by_status[status] ?? 0}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </article>
            <CountCard
              title={t("dashboard.queue")}
              count={view.queue_waiting}
              href="/people/queue"
              empty={t("dashboard.queueEmpty")}
              openLabel={t("dashboard.openList")}
            />
          </div>
          <section className="flex flex-col gap-3">
            <h2 className="text-lg font-semibold">{t("dashboard.recent")}</h2>
            {view.recent.length === 0 ? <EmptyState>{t("dashboard.recentEmpty")}</EmptyState> : null}
            <ul className="flex list-none flex-col gap-2 p-0">
              {view.recent.map((item) => (
                <li key={`${item.kind}-${item.document_id}-${item.at}`} className="rounded-md border border-border bg-card px-3 py-2">
                  <Link
                    href={item.kind === "review" ? `/upload/${item.document_id}/review` : `/upload/${item.document_id}`}
                    className="underline"
                  >
                    {item.filename}
                  </Link>
                  <p>
                    {item.kind === "review" ? t("dashboard.review") : t("dashboard.upload")}.{" "}
                    {formatWhen(item.at, i18n.language)}
                  </p>
                </li>
              ))}
            </ul>
          </section>
        </>
      ) : null}
    </section>
  );
}

function CountCard({
  title,
  count,
  href,
  empty,
  openLabel,
}: {
  title: string;
  count: number;
  href: string;
  empty: string;
  openLabel: string;
}) {
  return (
    <article className="flex flex-col gap-2 rounded-md border border-border bg-card p-4 shadow-[var(--shadow)]">
      <h2 className="text-lg font-semibold">{title}</h2>
      {count === 0 ? <EmptyState>{empty}</EmptyState> : <p className="text-2xl font-semibold">{count}</p>}
      <Link href={href} className="underline">
        {openLabel}
      </Link>
    </article>
  );
}
