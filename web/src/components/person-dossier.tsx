"use client";

import {
  Briefcase,
  Calendar,
  Car,
  Check,
  Clock,
  FileText,
  Fingerprint,
  MapPin,
  Network,
  Phone,
  Scissors,
  User,
  Users,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { formatWhen } from "@/lib/dates";
import { formatPhone, formatVehicle } from "@/lib/identifiers";
import type { PersonAppearance, PersonConnections, PersonDetail } from "@/lib/people";

export function PersonHero({
  person,
  connections,
}: {
  person: PersonDetail;
  connections: PersonConnections | null;
}) {
  const { t, i18n } = useTranslation();
  const latest = [...person.appearances].sort(
    (a, b) => (b.facts.offence_year ?? 0) - (a.facts.offence_year ?? 0),
  )[0];
  const facts = latest?.facts ?? {};
  const main = mainSpelling(connections);
  const names = unique([
    ...(main ? [main] : []),
    ...person.appearances.flatMap((item) => item.facts.names ?? []),
  ]);
  const aliases = unique(person.appearances.flatMap((item) => item.facts.aliases ?? [])).filter(
    (alias) => !names.includes(alias),
  );
  const phones = unique(person.appearances.flatMap((item) => item.facts.phones ?? []));
  const vehicles = unique(person.appearances.flatMap((item) => item.facts.vehicles ?? []));
  const dates = Object.values(connections?.cases ?? {})
    .map((item) => item.offence_on)
    .filter((value): value is string => Boolean(value))
    .sort();
  const stations = unique(
    Object.values(connections?.cases ?? {})
      .map((item) => item.station)
      .filter((value): value is string => Boolean(value)),
  );
  const identity = [
    facts.father ? `${facts.relation ?? "S/o"} ${facts.father}` : "",
    facts.age ? t("people.overview.age", { age: facts.age }) : "",
    facts.gender ?? "",
    facts.occupation ?? "",
  ].filter(Boolean);
  const repeat = person.appearances.length > 1;

  return (
    <header className="surface relative flex flex-col gap-5 overflow-hidden p-6">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 h-1.5 bg-[linear-gradient(90deg,var(--primary),var(--brand))]"
      />
      <div className="flex flex-col gap-5 sm:flex-row sm:items-start">
        <span
          aria-hidden="true"
          className="flex size-20 shrink-0 items-center justify-center rounded-2xl bg-secondary text-2xl font-bold text-secondary-foreground"
        >
          {initials(names[0] ?? "") || <User className="size-9" />}
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-[1.75rem] leading-tight break-words">
              {names[0] ?? t("people.personTitle")}
            </h1>
            {repeat ? (
              <span className="rounded-full bg-warning px-2.5 py-1 text-xs font-bold text-warning-foreground">
                {t("people.profile.repeat")}
              </span>
            ) : null}
          </div>
          {identity.length ? <p className="text-muted-foreground">{identity.join(" · ")}</p> : null}
          {facts.address ? (
            <p className="flex items-start gap-1.5 text-muted-foreground">
              <MapPin aria-hidden="true" className="mt-1 size-4 shrink-0" />
              {facts.address}
            </p>
          ) : null}
          {names.length > 1 || aliases.length ? (
            <p className="text-sm text-muted-foreground">
              {t("people.overview.alsoWritten", {
                names: [...names.slice(1), ...aliases].join(", "),
              })}
            </p>
          ) : null}
        </div>
        <div className="flex flex-wrap gap-2 self-start">
          <Link
            href={`/people/${person.id}/network`}
            className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground shadow-[0_1px_2px_rgb(15_23_42/0.12)] transition-colors hover:bg-[color-mix(in_srgb,var(--primary),black_14%)]"
          >
            <Network aria-hidden="true" className="size-4" />
            {t("people.network")}
          </Link>
          <Link
            href={`/map?person=${person.id}`}
            className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-border px-4 text-sm font-semibold hover:border-primary"
          >
            <MapPin aria-hidden="true" className="size-4" />
            {t("people.profile.mapButton")}
          </Link>
        </div>
      </div>

      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Figure
          icon={Briefcase}
          label={t("people.profile.cases")}
          value={String(person.appearances.length)}
        />
        <Figure
          icon={Calendar}
          label={t("people.profile.span")}
          value={
            dates.length
              ? dates.length > 1
                ? `${formatWhen(dates[0], i18n.language)} – ${formatWhen(dates[dates.length - 1], i18n.language)}`
                : formatWhen(dates[0], i18n.language)
              : "–"
          }
        />
        <Figure
          icon={Users}
          label={t("people.profile.linked")}
          value={connections ? String(connections.connections.length) : "–"}
        />
        <Figure
          icon={MapPin}
          label={t("people.profile.stations")}
          value={stations.join(", ") || "–"}
        />
      </dl>

      {phones.length || vehicles.length ? (
        <ul className="flex list-none flex-wrap gap-2 p-0">
          {phones.map((phone) => (
            <li
              key={phone}
              className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface-raised px-2.5 py-1 text-sm font-medium"
            >
              <Phone aria-hidden="true" className="size-3.5 text-muted-foreground" />
              {formatPhone(phone)}
            </li>
          ))}
          {vehicles.map((vehicle) => (
            <li
              key={vehicle}
              className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface-raised px-2.5 py-1 text-sm font-medium"
            >
              <Car aria-hidden="true" className="size-3.5 text-muted-foreground" />
              {formatVehicle(vehicle)}
            </li>
          ))}
        </ul>
      ) : null}
    </header>
  );
}

export function CaseTimeline({
  person,
  connections,
  onSplit,
}: {
  person: PersonDetail;
  connections: PersonConnections | null;
  onSplit: (appearance: PersonAppearance) => void;
}) {
  const { t, i18n } = useTranslation();
  const main = mainSpelling(connections);
  const items = person.appearances
    .map((appearance) => ({ appearance, info: connections?.cases[appearance.id] }))
    .sort((a, b) => (b.info?.offence_on ?? "").localeCompare(a.info?.offence_on ?? ""));
  return (
    <section className="flex flex-col gap-3" aria-labelledby="timeline-title">
      <h2 id="timeline-title" className="section-title">
        {t("people.profile.timeline", { count: items.length })}
      </h2>
      <ol className="flex list-none flex-col gap-0 border-s-2 border-border p-0 ps-6">
        {items.map(({ appearance, info }) => {
          const recorded = appearance.facts.names?.[0];
          const written =
            appearance.facts.aliases?.[0] ?? (main && recorded !== main ? recorded : undefined);
          const caseId = info?.case_id ?? appearance.case_id;
          const firNumber = info?.fir_number ?? appearance.fir_number;
          return (
            <li key={appearance.id} className="relative pb-5 last:pb-0">
              <span
                aria-hidden="true"
                className="absolute -start-[2.0625rem] top-4 size-4 rounded-full border-[3px] border-card bg-primary"
              />
              <article className="surface flex flex-col gap-3 p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="flex flex-col">
                    <span className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                      {formatWhen(info?.offence_on ?? null, i18n.language) ||
                        t("people.profile.noDate")}
                    </span>
                    {caseId ? (
                      <Link
                        href={`/cases/${caseId}`}
                        className="inline-flex min-h-11 items-center gap-1.5 text-lg font-semibold text-primary hover:underline"
                      >
                        <Briefcase aria-hidden="true" className="size-4" />
                        {t("people.profile.crime", { number: firNumber ?? "–" })}
                      </Link>
                    ) : (
                      <span className="text-lg font-semibold">{appearance.district}</span>
                    )}
                  </div>
                  {info?.status ? (
                    <span className="rounded-full bg-secondary px-2.5 py-1 text-xs font-semibold text-secondary-foreground">
                      {t(`cases.statuses.${info.status}`, { defaultValue: info.status })}
                    </span>
                  ) : null}
                </div>
                <p className="text-sm text-muted-foreground">
                  {[info?.nature_of_crime, info?.station, appearance.district]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
                {info?.title && info.title !== info.nature_of_crime ? (
                  <p className="text-sm">{info.title}</p>
                ) : null}
                {written ? (
                  <p className="text-xs text-muted-foreground">
                    {t("people.profile.writtenAs", { name: written })}
                  </p>
                ) : null}
                {info?.co_accused.length ? (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-xs font-semibold text-muted-foreground">
                      {t("people.profile.with")}
                    </span>
                    {info.co_accused.map((other) => (
                      <Link
                        key={other.id}
                        href={`/people/${other.id}`}
                        className="inline-flex min-h-9 items-center rounded-full border border-border px-3 text-sm hover:border-primary hover:text-primary"
                      >
                        {other.name || t("people.personTitle")}
                      </Link>
                    ))}
                  </div>
                ) : null}
                <div className="flex flex-wrap items-center gap-2 border-t border-border pt-3">
                  <Link
                    href={`/upload/${appearance.document_id}`}
                    className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-primary hover:underline"
                  >
                    <FileText aria-hidden="true" className="size-4" />
                    {t("people.profile.record")}
                  </Link>
                  {person.appearances.length > 1 ? (
                    <Button
                      type="button"
                      variant="outline"
                      className="ms-auto h-11 min-h-11 gap-2 px-4"
                      onClick={() => onSplit(appearance)}
                    >
                      <Scissors aria-hidden="true" />
                      {t("people.split")}
                    </Button>
                  ) : null}
                </div>
              </article>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

export function LinkedPeople({ connections }: { connections: PersonConnections | null }) {
  const { t } = useTranslation();
  const items = connections?.connections ?? [];
  return (
    <aside className="flex flex-col gap-3" aria-labelledby="linked-title">
      <h2 id="linked-title" className="section-title">
        {t("people.profile.linkedTitle")}
      </h2>
      {connections && connections.network_size > 2 ? (
        <p className="text-sm text-muted-foreground">
          {t("people.profile.networkSize", { count: connections.network_size })}
        </p>
      ) : null}
      {!connections ? (
        <p className="text-sm text-muted-foreground">{t("people.loading")}</p>
      ) : items.length === 0 ? (
        <p className="surface p-4 text-sm text-muted-foreground">{t("people.profile.noLinks")}</p>
      ) : (
        <ul className="flex list-none flex-col gap-2 p-0">
          {items.map((item) => (
            <li key={item.id}>
              <Link
                href={`/people/${item.id}`}
                className="surface flex flex-col gap-2 p-3 transition-colors hover:border-primary"
              >
                <span className="flex items-center justify-between gap-2">
                  <span className="font-semibold">{item.name || t("people.personTitle")}</span>
                  <span className="text-xs text-muted-foreground">
                    {t("people.overview.caseCount", { count: item.case_count })}
                  </span>
                </span>
                {item.address ? (
                  <span className="text-xs text-muted-foreground">{item.address}</span>
                ) : null}
                <span className="flex flex-wrap gap-1.5 text-xs font-medium">
                  {item.shared_cases ? (
                    <Reason icon={Briefcase}>
                      {t("people.profile.sharedCases", { count: item.shared_cases })}
                    </Reason>
                  ) : null}
                  {item.shared_phones.map((phone) => (
                    <Reason key={phone} icon={Phone}>
                      {t("people.profile.samePhone", { phone: formatPhone(phone) })}
                    </Reason>
                  ))}
                  {item.shared_vehicles.map((vehicle) => (
                    <Reason key={vehicle} icon={Car}>
                      {t("people.profile.sameVehicle", { vehicle: formatVehicle(vehicle) })}
                    </Reason>
                  ))}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </aside>
  );
}

export function NamesOnRecord({ connections }: { connections: PersonConnections | null }) {
  const { t, i18n } = useTranslation();
  const spellings = connections?.spellings ?? [];
  const waiting = connections?.possible_matches ?? [];
  if (spellings.length < 2 && waiting.length === 0) {
    return null;
  }
  return (
    <section className="flex flex-col gap-3" aria-labelledby="spellings-title">
      {spellings.length > 1 ? (
        <>
          <div className="flex flex-col gap-1">
            <h2 id="spellings-title" className="section-title">
              {t("people.profile.spellingsTitle")}
            </h2>
            <p className="text-sm text-muted-foreground">{t("people.profile.spellingsHint")}</p>
          </div>
          <ul className="flex list-none flex-col gap-2 p-0">
            {spellings.map((item) => (
              <li key={item.name} className="surface flex flex-col gap-1.5 p-3">
                <span className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-2 font-semibold">
                    <Fingerprint aria-hidden="true" className="size-4 text-primary" />
                    {item.name}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {t("people.profile.spellingCases", { count: item.cases })}
                  </span>
                </span>
                {item.main ? (
                  <span className="text-xs font-medium text-muted-foreground">
                    {t("people.profile.mainSpelling")}
                  </span>
                ) : item.link ? (
                  <span className="flex flex-col gap-1.5">
                    <span className="flex items-center gap-1 text-xs font-medium text-success-foreground">
                      <Check aria-hidden="true" className="size-3.5" />
                      {item.link.kind === "auto_link"
                        ? t("people.profile.linkedAuto", {
                            date: formatWhen(item.link.created_at, i18n.language),
                          })
                        : t("people.profile.linkedBy", {
                            name: item.link.actor_name,
                            date: formatWhen(item.link.created_at, i18n.language),
                          })}
                    </span>
                    <ReasonCodes codes={item.link.reasons} />
                  </span>
                ) : null}
              </li>
            ))}
          </ul>
        </>
      ) : null}
      {waiting.length ? (
        <div className="flex flex-col gap-2">
          <div className="flex flex-col gap-1">
            <h3 className="font-semibold">{t("people.profile.waitingTitle")}</h3>
            <p className="text-sm text-muted-foreground">{t("people.profile.waitingHint")}</p>
          </div>
          <ul className="flex list-none flex-col gap-2 p-0">
            {waiting.map((item) => (
              <li
                key={item.decision_id}
                className="flex flex-col gap-1.5 rounded-xl border border-warning-border bg-warning p-3 text-warning-foreground"
              >
                <span className="flex items-center justify-between gap-2">
                  <Link href={`/people/${item.person_id}`} className="font-semibold underline">
                    {item.name || t("people.personTitle")}
                  </Link>
                  {item.score !== null ? (
                    <span className="text-xs">
                      {t("people.profile.waitingScore", { score: item.score })}
                    </span>
                  ) : null}
                </span>
                <span className="flex items-center gap-1 text-xs">
                  <Clock aria-hidden="true" className="size-3.5" />
                  {t("people.profile.waitingItem", {
                    number: item.fir_number ?? "–",
                    station: item.station ?? "–",
                  })}
                </span>
                <ReasonCodes codes={item.reasons} against={item.against} />
                <Link
                  href="/people/queue"
                  className="flex min-h-11 w-fit items-center text-sm font-semibold underline"
                >
                  {t("people.profile.openReview")}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

function ReasonCodes({ codes, against = [] }: { codes: string[]; against?: string[] }) {
  const { t } = useTranslation();
  const shown = codes.filter((code) => code !== "contradicts");
  if (!shown.length && !against.length) {
    return null;
  }
  return (
    <span className="flex flex-wrap gap-1 text-xs">
      {shown.map((code) => (
        <span
          key={code}
          className="rounded-full bg-secondary px-2 py-0.5 text-secondary-foreground"
        >
          {t(`people.reasons.${code}`, { defaultValue: code })}
        </span>
      ))}
      {against.map((code) => (
        <span
          key={code}
          className="rounded-full border border-danger-edge bg-danger px-2 py-0.5 text-danger-foreground"
        >
          {t(`people.reasons.${code}`, { defaultValue: code })}
        </span>
      ))}
    </span>
  );
}

function Figure({ icon: Icon, label, value }: { icon: LucideIcon; label: string; value: string }) {
  return (
    <div className="flex items-start gap-2.5 rounded-xl bg-surface-raised p-3">
      <Icon aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-primary" />
      <div className="flex min-w-0 flex-col">
        <dt className="text-xs text-muted-foreground">{label}</dt>
        <dd className="font-semibold break-words">{value}</dd>
      </div>
    </div>
  );
}

function Reason({ icon: Icon, children }: { icon: LucideIcon; children: React.ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-secondary px-2 py-0.5 text-secondary-foreground">
      <Icon aria-hidden="true" className="size-3" />
      {children}
    </span>
  );
}

function mainSpelling(connections: PersonConnections | null): string | undefined {
  return connections?.spellings?.find((item) => item.main)?.name;
}

function unique(values: string[]): string[] {
  return [...new Set(values.filter(Boolean))];
}

function initials(name: string): string {
  return name
    .split(/[\s,]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}
