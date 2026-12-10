"use client";

import {
  Car,
  ChevronRight,
  Link2,
  MapPin,
  Network,
  Phone,
  Repeat,
  Search,
  Users,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { PeopleNav, PeopleNotices } from "@/components/people-shared";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { getPeopleOverview } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { formatWhen } from "@/lib/dates";
import type { PeopleOverview, PersonOverviewItem } from "@/lib/people";

type View = "repeat" | "recent" | "all";

const VIEWS: Record<View, { minCases: number; sort: "cases" | "recent" | "name" }> = {
  repeat: { minCases: 2, sort: "cases" },
  recent: { minCases: 1, sort: "recent" },
  all: { minCases: 1, sort: "name" },
};

export function PeopleBrowser() {
  const { t } = useTranslation();
  const [view, setView] = useState<View>("repeat");
  const [query, setQuery] = useState("");
  const [submitted, setSubmitted] = useState("");
  const [data, setData] = useState<PeopleOverview | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    getPeopleOverview(token, { q: submitted, ...VIEWS[view] })
      .then((result) => {
        if (!cancelled) {
          setData(result);
          setError("");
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
  }, [t, view, submitted]);

  async function loadMore() {
    const token = readToken();
    if (!token || !data) {
      return;
    }
    setLoadingMore(true);
    try {
      const next = await getPeopleOverview(token, {
        q: submitted,
        ...VIEWS[view],
        offset: data.people.length,
      });
      setData({ ...next, people: [...data.people, ...next.people] });
    } catch {
      setError(t("people.failed"));
    } finally {
      setLoadingMore(false);
    }
  }

  const summary = data?.summary;
  const people = data?.people ?? [];
  return (
    <section className="flex flex-col gap-6">
      <PageHeader
        title={t("people.title")}
        icon={Users}
        description={t("people.overview.description")}
      >
        <PeopleNav current="people" />
      </PageHeader>
      <PeopleNotices status={data?.status ?? null} showMachine={false} />

      <ul className="grid list-none grid-cols-2 gap-3 p-0 lg:grid-cols-4">
        <Stat icon={Users} label={t("people.overview.statPeople")} value={summary?.people} />
        <Stat
          icon={Repeat}
          label={t("people.overview.statRepeat")}
          value={summary?.repeat_offenders}
          tone="warning"
        />
        <Stat
          icon={Network}
          label={t("people.overview.statNetworks")}
          value={summary?.networks}
          hint={
            summary ? t("people.overview.statNetworksHint", { count: summary.in_networks }) : ""
          }
        />
        <Stat
          icon={Link2}
          label={t("people.overview.statShared")}
          value={summary ? summary.shared_phones + summary.shared_vehicles : undefined}
          hint={
            summary
              ? t("people.overview.statSharedHint", {
                  phones: summary.shared_phones,
                  vehicles: summary.shared_vehicles,
                })
              : ""
          }
        />
      </ul>

      <div className="surface flex flex-col gap-4 p-4 sm:p-5">
        <form
          className="flex flex-col gap-3 sm:flex-row sm:items-end"
          onSubmit={(event) => {
            event.preventDefault();
            setSubmitted(query.trim());
          }}
        >
          <label className="flex flex-1 flex-col gap-1.5 text-sm font-semibold">
            {t("people.overview.searchLabel")}
            <input
              className="field"
              value={query}
              placeholder={t("people.overview.searchHint")}
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>
          <Button type="submit" className="h-11 min-h-11 gap-2 px-5">
            <Search aria-hidden="true" />
            {t("people.search")}
          </Button>
        </form>
        <div
          role="group"
          aria-label={t("people.overview.viewLabel")}
          className="flex flex-wrap gap-2"
        >
          {(Object.keys(VIEWS) as View[]).map((key) => (
            <button
              key={key}
              type="button"
              aria-pressed={view === key}
              onClick={() => setView(key)}
              className="min-h-11 rounded-full border border-border px-4 text-sm font-semibold transition-colors hover:border-primary aria-pressed:border-primary aria-pressed:bg-primary aria-pressed:text-primary-foreground"
            >
              {t(`people.overview.views.${key}`)}
            </button>
          ))}
        </div>
      </div>

      {error ? (
        <p
          role="alert"
          className="rounded-lg border border-danger-edge bg-danger px-3.5 py-2.5 text-sm font-medium text-danger-foreground"
        >
          {error}
        </p>
      ) : null}
      <p aria-live="polite" className="text-sm font-medium text-muted-foreground">
        {data
          ? t("people.overview.showing", { shown: people.length, total: data.total })
          : t("people.loading")}
      </p>
      {data && people.length === 0 ? (
        <EmptyState icon={Users}>{submitted ? t("people.empty") : t("people.none")}</EmptyState>
      ) : null}
      <ul className="grid list-none gap-4 p-0 md:grid-cols-2 xl:grid-cols-3">
        {people.map((person) => (
          <PersonTile key={person.id} person={person} />
        ))}
      </ul>
      {data && people.length < data.total ? (
        <Button
          variant="secondary"
          className="self-center"
          onClick={() => void loadMore()}
          disabled={loadingMore}
        >
          {t("people.overview.more")}
        </Button>
      ) : null}
    </section>
  );
}

function Stat({
  icon: Icon,
  label,
  value,
  hint,
  tone,
}: {
  icon: LucideIcon;
  label: string;
  value: number | undefined;
  hint?: string;
  tone?: "warning";
}) {
  return (
    <li className="surface flex items-start gap-3 p-4">
      <span
        className={`icon-tile size-10 shrink-0 ${tone === "warning" ? "bg-warning text-warning-foreground" : "bg-secondary text-secondary-foreground"}`}
      >
        <Icon aria-hidden="true" className="size-5" />
      </span>
      <div className="flex min-w-0 flex-col">
        <span className="text-2xl leading-tight font-bold tabular-nums">
          {value === undefined ? "–" : value.toLocaleString()}
        </span>
        <span className="text-sm font-medium text-muted-foreground">{label}</span>
        {hint ? <span className="text-xs text-muted-foreground">{hint}</span> : null}
      </div>
    </li>
  );
}

function PersonTile({ person }: { person: PersonOverviewItem }) {
  const { t, i18n } = useTranslation();
  const repeat = person.case_count > 1;
  const identity = [
    person.father ? `${person.relation ?? "S/o"} ${person.father}` : "",
    person.age ? t("people.overview.age", { age: person.age }) : "",
    person.occupation ?? "",
  ].filter(Boolean);
  return (
    <li className="surface relative flex flex-col gap-4 overflow-hidden p-5">
      {repeat ? (
        <span
          aria-hidden="true"
          className="absolute inset-y-0 start-0 w-1 bg-[linear-gradient(180deg,var(--brand),var(--primary))]"
        />
      ) : null}
      <div className="flex items-start gap-3">
        <span
          aria-hidden="true"
          className="flex size-12 shrink-0 items-center justify-center rounded-full bg-secondary text-base font-bold text-secondary-foreground"
        >
          {initials(person.name)}
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <p className="font-semibold break-words">{person.name || t("people.personTitle")}</p>
          {identity.length ? (
            <p className="text-xs text-muted-foreground">{identity.join(" · ")}</p>
          ) : null}
          {person.address ? (
            <p className="flex items-start gap-1 text-sm text-muted-foreground">
              <MapPin aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
              <span>{person.address}</span>
            </p>
          ) : null}
        </div>
        <span
          className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-bold ${repeat ? "bg-warning text-warning-foreground" : "bg-secondary text-secondary-foreground"}`}
        >
          {t("people.overview.caseCount", { count: person.case_count })}
        </span>
      </div>

      {person.aliases.length ? (
        <p className="text-xs text-muted-foreground">
          {t("people.overview.alsoWritten", { names: person.aliases.join(", ") })}
        </p>
      ) : null}

      <dl className="grid grid-cols-2 gap-2 text-sm">
        <div className="rounded-lg bg-surface-raised px-3 py-2">
          <dt className="text-xs text-muted-foreground">{t("people.overview.lastOffence")}</dt>
          <dd className="font-medium">{formatWhen(person.last_offence, i18n.language) || "–"}</dd>
        </div>
        <div className="rounded-lg bg-surface-raised px-3 py-2">
          <dt className="text-xs text-muted-foreground">{t("people.overview.station")}</dt>
          <dd className="truncate font-medium">{person.stations.join(", ") || "–"}</dd>
        </div>
      </dl>

      <ul className="flex list-none flex-wrap gap-1.5 p-0 text-xs font-medium">
        {person.linked_count ? (
          <Chip icon={Users}>{t("people.overview.linked", { count: person.linked_count })}</Chip>
        ) : null}
        {person.shared_phone ? <Chip icon={Phone}>{t("people.overview.sharedPhone")}</Chip> : null}
        {person.shared_vehicle ? (
          <Chip icon={Car}>{t("people.overview.sharedVehicle")}</Chip>
        ) : null}
        {person.natures.map((nature) => (
          <li key={nature} className="rounded-full border border-border px-2.5 py-1">
            {nature}
          </li>
        ))}
      </ul>

      <div className="mt-auto flex gap-2">
        <Link
          href={`/people/${person.id}`}
          className="group inline-flex min-h-11 flex-1 items-center justify-between gap-2 rounded-lg border border-border bg-surface-raised px-3.5 text-sm font-semibold text-primary transition-colors hover:border-primary/40 hover:bg-secondary"
        >
          {t("people.overview.openProfile")}
          <ChevronRight
            aria-hidden="true"
            className="size-4 transition-transform group-hover:translate-x-0.5"
          />
        </Link>
        {person.linked_count || person.shared_phone || person.shared_vehicle ? (
          <Link
            href={`/people/${person.id}/network`}
            aria-label={t("people.overview.networkFor", { name: person.name })}
            className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-lg border border-border text-primary transition-colors hover:border-primary/40 hover:bg-secondary"
          >
            <Network aria-hidden="true" className="size-4" />
          </Link>
        ) : null}
      </div>
    </li>
  );
}

function Chip({ icon: Icon, children }: { icon: LucideIcon; children: React.ReactNode }) {
  return (
    <li className="inline-flex items-center gap-1 rounded-full bg-secondary px-2.5 py-1 text-secondary-foreground">
      <Icon aria-hidden="true" className="size-3.5" />
      {children}
    </li>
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
