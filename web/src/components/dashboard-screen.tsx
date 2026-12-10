"use client";

import {
  ArrowRight,
  Briefcase,
  ChevronRight,
  CircleCheck,
  FileClock,
  FileUp,
  Upload,
  Users,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "@/components/auth-context";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, getDashboard, type DashboardView } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { formatWhen } from "@/lib/documents";

const STATUSES = ["open", "under_investigation", "chargesheet_filed", "closed"] as const;

/* Status colours reuse the badge marks so the bar and the case list agree. */
const STATUS_COLOR: Record<(typeof STATUSES)[number], string> = {
  open: "var(--info-border)",
  under_investigation: "var(--warning-border)",
  chargesheet_filed: "var(--success-border)",
  closed: "var(--muted-foreground)",
};

export function DashboardScreen() {
  const { t, i18n } = useTranslation();
  const { user } = useAuth();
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

  const totalCases = view
    ? STATUSES.reduce((sum, status) => sum + (view.cases_by_status[status] ?? 0), 0)
    : 0;

  return (
    <section className="flex flex-col gap-8">
      <Hero name={user?.full_name ?? ""} title={t("dashboard.title")} />
      {error ? <p role="alert">{t("cases.failed")}</p> : null}
      {!view && !error ? <Skeleton label={t("common.loading")} /> : null}
      {view ? (
        <>
          <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3 lg:grid-rows-2">
            <StatCard
              className="lg:col-start-1 lg:row-start-1"
              icon={FileClock}
              tint="info"
              title={t("dashboard.waiting")}
              count={view.waiting_review}
              href="/upload"
              empty={t("dashboard.waitingEmpty")}
              openLabel={t("dashboard.openList")}
            />
            <article className="surface flex flex-col gap-5 p-5 md:col-span-2 lg:col-span-2 lg:col-start-2 lg:row-span-2 lg:row-start-1">
              <div className="flex items-start justify-between gap-3">
                <div className="flex flex-col gap-1">
                  <h2 className="text-sm font-semibold text-muted-foreground">
                    {t("dashboard.cases")}
                  </h2>
                  <p className="text-[2rem] leading-none font-bold tracking-tight">{totalCases}</p>
                </div>
                <span className="icon-tile bg-secondary text-secondary-foreground">
                  <Briefcase aria-hidden="true" className="size-5" />
                </span>
              </div>
              {totalCases === 0 ? (
                <EmptyState>{t("dashboard.casesEmpty")}</EmptyState>
              ) : (
                <>
                  <div
                    aria-hidden="true"
                    className="flex h-3 w-full gap-0.5 overflow-hidden rounded-full bg-muted"
                  >
                    {STATUSES.map((status) => {
                      const count = view.cases_by_status[status] ?? 0;
                      return count > 0 ? (
                        <span
                          key={status}
                          className="h-full first:rounded-s-full last:rounded-e-full"
                          style={{
                            width: `${(count / totalCases) * 100}%`,
                            background: STATUS_COLOR[status],
                          }}
                        />
                      ) : null;
                    })}
                  </div>
                  <ul className="grid list-none gap-3 p-0 sm:grid-cols-2">
                    {STATUSES.map((status) => (
                      <li key={status}>
                        <Link
                          href={`/cases?status=${status}`}
                          className="surface-inset surface-link group flex min-h-16 items-center gap-3 px-4 py-3"
                        >
                          <span
                            aria-hidden="true"
                            className="h-8 w-1 shrink-0 rounded-full"
                            style={{ background: STATUS_COLOR[status] }}
                          />
                          <span className="flex-1 text-sm font-medium group-hover:underline">
                            {t(`cases.statuses.${status}`)}
                            <span className="sr-only">: </span>
                          </span>
                          <span className="text-2xl font-bold tracking-tight">
                            {view.cases_by_status[status] ?? 0}
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </article>
            <StatCard
              className="lg:col-start-1 lg:row-start-2"
              icon={Users}
              tint="warning"
              title={t("dashboard.queue")}
              count={view.queue_waiting}
              href="/people/queue"
              empty={t("dashboard.queueEmpty")}
              openLabel={t("dashboard.openList")}
            />
          </div>
          <section className="surface flex flex-col" aria-labelledby="recent-title">
            <div className="flex items-center justify-between gap-3 border-b border-border px-5 py-4">
              <h2 id="recent-title" className="section-title">
                {t("dashboard.recent")}
              </h2>
            </div>
            {view.recent.length === 0 ? (
              <div className="p-5">
                <EmptyState>{t("dashboard.recentEmpty")}</EmptyState>
              </div>
            ) : null}
            <ul className="flex list-none flex-col p-2">
              {view.recent.map((item) => {
                const reviewed = item.kind === "review";
                const Icon = reviewed ? CircleCheck : FileUp;
                return (
                  <li key={`${item.kind}-${item.document_id}-${item.at}`}>
                    <Link
                      href={
                        reviewed
                          ? `/upload/${item.document_id}/review`
                          : `/upload/${item.document_id}`
                      }
                      className="group flex min-h-14 items-center gap-3.5 rounded-lg px-3 py-2.5 transition-colors hover:bg-muted"
                    >
                      <span
                        className={`icon-tile size-9 ${
                          reviewed ? "bg-success text-success-border" : "bg-info text-info-border"
                        }`}
                      >
                        <Icon aria-hidden="true" className="size-4" />
                      </span>
                      <span className="flex min-w-0 flex-1 flex-col">
                        <span className="truncate font-medium group-hover:underline">
                          {item.filename}
                        </span>
                        <span className="text-sm text-muted-foreground">
                          {reviewed ? t("dashboard.review") : t("dashboard.upload")}.{" "}
                          {formatWhen(item.at, i18n.language)}
                        </span>
                      </span>
                      <ChevronRight
                        aria-hidden="true"
                        className="size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5"
                      />
                    </Link>
                  </li>
                );
              })}
            </ul>
          </section>
        </>
      ) : null}
    </section>
  );
}

function Hero({ name, title }: { name: string; title: string }) {
  const { t } = useTranslation();
  // The hour is read on the client only: prerendering must not depend on the clock.
  const hour = useSyncExternalStore(
    subscribeNever,
    () => new Date().getHours(),
    () => null,
  );
  const greetingKey =
    hour === null
      ? null
      : hour < 12
        ? "dashboard.greetingMorning"
        : hour < 17
          ? "dashboard.greetingAfternoon"
          : "dashboard.greetingEvening";
  const actions: Array<{ href: string; label: string; icon: LucideIcon; primary?: boolean }> = [
    { href: "/upload", label: t("dashboard.actionUpload"), icon: Upload, primary: true },
    { href: "/cases", label: t("dashboard.actionCases"), icon: Briefcase },
    { href: "/people/queue", label: t("dashboard.actionQueue"), icon: Users },
  ];
  return (
    <header className="relative overflow-hidden rounded-2xl border border-sidebar-border bg-sidebar px-6 py-7 text-sidebar-foreground shadow-[var(--shadow-lg)] md:px-8">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute in-data-[contrast=high]:hidden -end-16 -top-24 size-72 rounded-full bg-[radial-gradient(circle,rgb(245_158_11/0.28),transparent_70%)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute in-data-[contrast=high]:hidden -bottom-32 end-40 size-72 rounded-full bg-[radial-gradient(circle,rgb(59_130_246/0.25),transparent_70%)]"
      />
      <div className="relative flex flex-col gap-5">
        <div className="flex flex-col gap-1.5">
          <p className="eyebrow text-sidebar-muted!">{title}</p>
          <h1 className="text-[1.75rem] leading-tight text-sidebar-accent-foreground md:text-[2rem]">
            {name && greetingKey ? t(greetingKey, { name }) : title}
          </h1>
          <p className="text-sidebar-muted">{t("dashboard.subtitle")}</p>
        </div>
        <nav aria-label={t("dashboard.quickActions")}>
          <ul className="flex list-none flex-wrap gap-2 p-0">
            {actions.map((action) => {
              const Icon = action.icon;
              return (
                <li key={action.href}>
                  <Link
                    href={action.href}
                    className={`inline-flex min-h-11 items-center gap-2 rounded-lg px-4 text-sm font-semibold transition-colors ${
                      action.primary
                        ? "bg-sidebar-primary text-sidebar-primary-foreground hover:bg-[color-mix(in_srgb,var(--sidebar-primary),white_15%)]"
                        : "border border-sidebar-border bg-sidebar-accent text-sidebar-accent-foreground hover:bg-[rgb(255_255_255/0.14)]"
                    }`}
                  >
                    <Icon aria-hidden="true" className="size-4" />
                    {action.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      </div>
    </header>
  );
}

function subscribeNever() {
  return () => {};
}

const TINTS = {
  info: "bg-info text-info-border",
  warning: "bg-warning text-warning-border",
} as const;

function StatCard({
  className = "",
  icon: Icon,
  tint,
  title,
  count,
  href,
  empty,
  openLabel,
}: {
  className?: string;
  icon: LucideIcon;
  tint: keyof typeof TINTS;
  title: string;
  count: number;
  href: string;
  empty: string;
  openLabel: string;
}) {
  return (
    <article className={`surface flex flex-col gap-4 p-5 ${className}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h2 className="text-sm font-semibold text-muted-foreground">{title}</h2>
          {count === 0 ? null : (
            <p className="text-[2rem] leading-none font-bold tracking-tight">{count}</p>
          )}
        </div>
        <span className={`icon-tile ${TINTS[tint]}`}>
          <Icon aria-hidden="true" className="size-5" />
        </span>
      </div>
      {count === 0 ? <EmptyState>{empty}</EmptyState> : null}
      <Link
        href={href}
        className="group mt-auto inline-flex min-h-9 w-fit items-center gap-1.5 text-sm font-semibold text-primary"
      >
        <span className="underline decoration-transparent underline-offset-2 group-hover:decoration-current">
          {openLabel}
        </span>
        <ArrowRight
          aria-hidden="true"
          className="size-4 transition-transform group-hover:translate-x-0.5"
        />
      </Link>
    </article>
  );
}
