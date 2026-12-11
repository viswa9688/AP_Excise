"use client";

import {
  AlertTriangle,
  Briefcase,
  Clock,
  Globe2,
  ListChecks,
  MapPin,
  Network,
  Route,
  Search,
  ShieldAlert,
  UserRound,
  Users,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { CaseTopic } from "@/lib/case-brief";
import { formatWhen } from "@/lib/dates";
import type {
  Associate,
  BorderSignal,
  Dossier,
  DossierAction,
  DossierCase,
  DossierTopic,
  Role,
} from "@/lib/dossier";

type Translate = ReturnType<typeof useTranslation>["t"];

/** Ask a follow-up about a person or a case. A plain question (no context) goes on as typed. */
export type AskFollowUp = (
  text: string,
  context?: { personId?: string; caseId?: string; focus: DossierTopic | CaseTopic },
) => void;

const RISK_TONE: Record<Dossier["risk"]["level"], BadgeTone> = {
  high: "danger",
  medium: "warning",
  low: "neutral",
};

const SECTIONS: Array<{ topic: Exclude<DossierTopic, "summary">; icon: LucideIcon }> = [
  { topic: "network", icon: Users },
  { topic: "geography", icon: MapPin },
  { topic: "cross_border", icon: Globe2 },
  { topic: "role", icon: Search },
  { topic: "timeline", icon: Clock },
  { topic: "wanted", icon: ShieldAlert },
  { topic: "actions", icon: ListChecks },
];

export function DossierAnswer({
  dossier,
  focus,
  onAsk,
}: {
  dossier: Dossier;
  focus: DossierTopic;
  onAsk: AskFollowUp;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.language;
  const identity = dossier.identity;
  const findings = keyFindings(dossier, t, language);
  const ordered =
    focus === "summary"
      ? SECTIONS
      : [
          ...SECTIONS.filter((section) => section.topic === focus),
          ...SECTIONS.filter((section) => section.topic !== focus),
        ];
  const details = [
    identity.fathers[0] ? t("assistant.people.father", { name: identity.fathers[0] }) : "",
    identity.age ? t("assistant.people.age", { age: identity.age }) : "",
    identity.occupations[0] ?? "",
  ].filter(Boolean);

  return (
    <article className="flex w-full max-w-[95%] flex-col gap-4 rounded-2xl rounded-bl-sm border border-border bg-card p-4">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <span className="icon-tile size-10 shrink-0 rounded-full bg-secondary text-secondary-foreground">
            <UserRound aria-hidden="true" className="size-5" />
          </span>
          <div className="flex min-w-0 flex-col gap-0.5">
            <p className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
              {t("dossier.kicker")}
            </p>
            <h3 className="text-lg font-semibold">{dossier.name}</h3>
            {identity.names.length > 1 ? (
              <p className="text-sm text-muted-foreground">
                {t("dossier.alsoWritten", { names: identity.names.slice(1).join(", ") })}
              </p>
            ) : null}
            {details.length ? (
              <p className="text-sm text-muted-foreground">{details.join(" · ")}</p>
            ) : null}
            {identity.addresses[0] ? (
              <p className="text-sm text-muted-foreground">{identity.addresses.join("; ")}</p>
            ) : null}
            {identity.phones.length ? (
              <p className="text-sm text-muted-foreground">
                {t("dossier.phones", { phones: identity.phones.join(", ") })}
              </p>
            ) : null}
          </div>
        </div>
        <div className="flex flex-col items-end gap-1.5">
          <Badge tone={RISK_TONE[dossier.risk.level]}>
            {t(`dossier.risk.${dossier.risk.level}`)}
          </Badge>
          <span className="text-xs text-muted-foreground">
            {dossier.risk.reasons.map((reason) => t(`dossier.reasons.${reason}`)).join(" · ")}
          </span>
        </div>
      </header>

      <section aria-label={t("dossier.findings")} className="flex flex-col gap-2">
        <h4 className="text-sm font-semibold">{t("dossier.findings")}</h4>
        <ul className="flex flex-col gap-1.5">
          {findings.map((line) => (
            <li key={line} className="flex gap-2 text-[0.95rem] leading-relaxed">
              <span
                aria-hidden="true"
                className="mt-2.5 size-1.5 shrink-0 rounded-full bg-primary"
              />
              <span>{line}</span>
            </li>
          ))}
        </ul>
      </section>

      <div className="flex flex-col gap-2">
        {ordered.map(({ topic, icon }) => (
          <Section
            key={`${dossier.person_id}-${focus}-${topic}`}
            topic={topic}
            icon={icon}
            open={topic === focus}
            title={t(`dossier.topics.${topic}`)}
          >
            {topic === "network" ? <NetworkSection dossier={dossier} /> : null}
            {topic === "geography" ? <GeographySection dossier={dossier} /> : null}
            {topic === "cross_border" ? <BorderSection dossier={dossier} /> : null}
            {topic === "role" ? <RoleSection roles={dossier.roles} /> : null}
            {topic === "timeline" ? <TimelineSection dossier={dossier} /> : null}
            {topic === "wanted" ? <WantedSection dossier={dossier} /> : null}
            {topic === "actions" ? <ActionsSection actions={dossier.actions} /> : null}
          </Section>
        ))}
      </div>

      <div className="flex flex-wrap gap-2">
        <Button asChild variant="secondary">
          <Link href={`/people/${dossier.person_id}`}>
            <UserRound aria-hidden="true" className="size-4" />
            {t("assistant.people.profile")}
          </Link>
        </Button>
        <Button asChild variant="secondary">
          <Link href={`/people/${dossier.person_id}/network`}>
            <Network aria-hidden="true" className="size-4" />
            {t("assistant.people.network")}
          </Link>
        </Button>
        <Button asChild variant="secondary">
          <Link href={`/map?person=${dossier.person_id}`}>
            <Route aria-hidden="true" className="size-4" />
            {t("dossier.mapPerson")}
          </Link>
        </Button>
        {dossier.map_people.length > 1 ? (
          <Button asChild variant="secondary">
            <Link href={`/map?people=${dossier.map_people.join(",")}`}>
              <MapPin aria-hidden="true" className="size-4" />
              {t("dossier.mapGroup")}
            </Link>
          </Button>
        ) : null}
      </div>

      <FollowUps dossier={dossier} focus={focus} onAsk={onAsk} />

      <p className="text-xs text-muted-foreground">{t("dossier.privacy")}</p>
    </article>
  );
}

export function Section({
  topic,
  icon: Icon,
  title,
  open,
  children,
}: {
  topic: string;
  icon: LucideIcon;
  title: string;
  open: boolean;
  children: ReactNode;
}) {
  return (
    <details open={open} className="group rounded-xl border border-border bg-background">
      <summary className="flex min-h-11 cursor-pointer items-center gap-2 px-3 py-2 text-sm font-semibold">
        <Icon aria-hidden="true" className="size-4 shrink-0 text-primary" />
        <span id={`dossier-${topic}`}>{title}</span>
      </summary>
      <div className="flex flex-col gap-3 border-t border-border px-3 py-3 text-sm">{children}</div>
    </details>
  );
}

function NetworkSection({ dossier }: { dossier: Dossier }) {
  const { t, i18n } = useTranslation();
  const network = dossier.network;
  if (!network.associates.length) {
    return <p>{t("dossier.network.none")}</p>;
  }
  return (
    <>
      <p>
        {t("dossier.network.intro", {
          count: network.total,
          size: network.network_size,
          crews: network.crews,
        })}
      </p>
      {network.total > network.associates.length ? (
        <p className="text-xs text-muted-foreground">
          {t("dossier.network.more", { shown: network.associates.length, total: network.total })}
        </p>
      ) : null}
      <ul className="flex flex-col gap-2">
        {network.associates.map((item) => (
          <AssociateRow key={item.id} item={item} language={i18n.language} />
        ))}
      </ul>
    </>
  );
}

function AssociateRow({ item, language }: { item: Associate; language: string }) {
  const { t } = useTranslation();
  const links = [
    item.shared_cases ? t("dossier.network.sharedCases", { count: item.shared_cases }) : "",
    item.shared_phones.length
      ? t("dossier.network.sharedPhone", { phones: item.shared_phones.join(", ") })
      : "",
    item.shared_vehicles.length
      ? t("dossier.network.sharedVehicle", { plates: item.shared_vehicles.join(", ") })
      : "",
  ].filter(Boolean);
  const where = item.stations
    .map((entry) => t("dossier.countedPlace", { name: entry.name, count: entry.count }))
    .join(", ");
  const what = item.kinds
    .map((entry) => `${t(`map.kinds.${entry.kind}`)} (${entry.count})`)
    .join(", ");
  return (
    <li className="flex flex-col gap-1 rounded-lg border border-border p-2.5">
      <div className="flex flex-wrap items-center gap-2">
        <Link
          href={`/people/${item.id}`}
          className="inline-flex min-h-11 items-center font-semibold text-primary hover:underline"
        >
          {item.name || t("assistant.people.unnamed")}
        </Link>
        <span className="text-xs text-muted-foreground">
          {t("assistant.people.cases", { count: item.case_count })}
          {item.own_cases > 0 ? ` · ${t("dossier.network.own", { count: item.own_cases })}` : ""}
        </span>
        {item.wanted ? (
          <Badge tone="danger">{t("dossier.network.wanted", { count: item.wanted })}</Badge>
        ) : null}
        {item.home_states.length ? (
          <Badge tone="warning">{item.home_states.join(", ")}</Badge>
        ) : null}
      </div>
      <p className="text-muted-foreground">{links.join(" · ")}</p>
      {where ? <p>{t("dossier.network.where", { places: where })}</p> : null}
      {what ? <p>{t("dossier.network.what", { kinds: what })}</p> : null}
      <p className="text-xs text-muted-foreground">
        {[
          item.litres ? t("dossier.litres", { value: item.litres }) : "",
          item.last_on
            ? t("dossier.network.last", { date: formatWhen(item.last_on, language) })
            : "",
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
    </li>
  );
}

function GeographySection({ dossier }: { dossier: Dossier }) {
  const { t } = useTranslation();
  const geo = dossier.geography;
  return (
    <>
      <p>
        {t("dossier.geo.stations", {
          places: geo.stations
            .map((entry) => t("dossier.countedPlace", { name: entry.name, count: entry.count }))
            .join(", "),
        })}
      </p>
      <p>{t("dossier.geo.districts", { districts: geo.districts.join(", ") })}</p>
      {geo.spread_km ? <p>{t("dossier.geo.spread", { km: geo.spread_km })}</p> : null}
      {geo.home_districts.length ? (
        <p>{t("dossier.geo.home", { districts: geo.home_districts.join(", ") })}</p>
      ) : null}
      {geo.gang_stations.length && dossier.network.associates.length ? (
        <p>
          {t("dossier.geo.gang", {
            places: geo.gang_stations
              .map((entry) => t("dossier.countedPlace", { name: entry.name, count: entry.count }))
              .join(", "),
            districts: geo.gang_districts.join(", "),
          })}
        </p>
      ) : null}
      {geo.placed < dossier.timeline.case_count ? (
        <p className="text-xs text-muted-foreground">
          {t("dossier.geo.unplaced", { count: dossier.timeline.case_count - geo.placed })}
        </p>
      ) : null}
    </>
  );
}

function BorderSection({ dossier }: { dossier: Dossier }) {
  const { t } = useTranslation();
  const signals = dossier.cross_border.signals;
  if (!signals.length) {
    return <p>{t("dossier.border.none")}</p>;
  }
  return (
    <>
      <p>
        {dossier.cross_border.interstate
          ? t("dossier.border.interstate", { states: dossier.cross_border.states.join(", ") })
          : t("dossier.border.withinState")}
      </p>
      <ul className="flex list-disc flex-col gap-1 ps-5">
        {signals.map((signal, index) => (
          <li key={index}>{borderLine(signal, t)}</li>
        ))}
      </ul>
    </>
  );
}

function borderLine(signal: BorderSignal, t: Translate): string {
  switch (signal.type) {
    case "home_state":
      return t("dossier.border.home", { state: signal.state, who: signal.who });
    case "associate_state":
      return t("dossier.border.associate", { state: signal.state, who: signal.who });
    case "non_duty_paid":
      return t("dossier.border.ndpl", { number: signal.fir_number ?? "—" });
    case "vehicle_state":
      return t("dossier.border.vehicle", { state: signal.state, plate: signal.plate });
    case "cross_district":
      return t("dossier.border.crossDistrict", { districts: signal.districts.join(", ") });
    case "away_from_home":
      return t("dossier.border.away", { districts: signal.districts.join(", ") });
    case "gang_districts":
      return t("dossier.border.gangDistricts", { districts: signal.districts.join(", ") });
  }
}

function RoleSection({ roles }: { roles: Role[] }) {
  const { t } = useTranslation();
  if (!roles.length) {
    return <p>{t("dossier.role.none")}</p>;
  }
  return (
    <ul className="flex flex-col gap-1.5">
      {roles.map((role) => (
        <li key={role.role} className="flex flex-col">
          <span className="font-semibold">{t(`dossier.role.names.${role.role}`)}</span>
          <span className="text-muted-foreground">{roleWhy(role, t)}</span>
        </li>
      ))}
    </ul>
  );
}

function roleWhy(role: Role, t: Translate): string {
  switch (role.role) {
    case "supplier":
      return t("dossier.role.why.supplier", { count: role.groups });
    case "gang_core":
      return t("dossier.role.why.gang_core", { count: role.associates });
    case "transporter":
      return role.occupation
        ? t("dossier.role.why.transporterJob", { count: role.cases })
        : t("dossier.role.why.transporter", { count: role.cases });
    default:
      return t(`dossier.role.why.${role.role}`, { count: role.cases });
  }
}

function TimelineSection({ dossier }: { dossier: Dossier }) {
  const { t, i18n } = useTranslation();
  const line = dossier.timeline;
  return (
    <>
      <p>
        {line.first_on && line.last_on && line.case_count > 1
          ? t("dossier.time.span", {
              count: line.case_count,
              first: formatWhen(line.first_on, i18n.language),
              last: formatWhen(line.last_on, i18n.language),
            })
          : t("assistant.people.cases", { count: line.case_count })}
        {line.average_gap_days ? ` ${t("dossier.time.gap", { days: line.average_gap_days })}` : ""}
      </p>
      {line.by_year.length > 1 ? (
        <p>
          {t("dossier.time.years", {
            years: line.by_year.map((entry) => `${entry.year}: ${entry.count}`).join(", "),
          })}
        </p>
      ) : null}
      {line.total_litres ? (
        <p>
          {t("dossier.time.volume", {
            total: line.total_litres,
            largest: line.largest_litres ?? 0,
          })}
          {line.volume_trend ? ` ${t(`dossier.time.trend.${line.volume_trend}`)}` : ""}
        </p>
      ) : null}
      <CaseList cases={dossier.cases} />
      {dossier.hidden_case_count ? (
        <p className="text-xs text-muted-foreground">
          {t("assistant.people.hidden", { count: dossier.hidden_case_count })}
        </p>
      ) : null}
    </>
  );
}

function WantedSection({ dossier }: { dossier: Dossier }) {
  const { t } = useTranslation();
  const wanted = dossier.wanted;
  return (
    <>
      {wanted.cases.length ? (
        <>
          <p className="flex items-start gap-2 font-semibold">
            <AlertTriangle
              aria-hidden="true"
              className="mt-0.5 size-4 shrink-0 text-danger-border"
            />
            {t("dossier.wanted.open", { count: wanted.cases.length })}
          </p>
          <CaseList cases={wanted.cases} />
        </>
      ) : (
        <p>{t("dossier.wanted.clear", { count: wanted.arrested })}</p>
      )}
      {wanted.associates.length ? (
        <div className="flex flex-col gap-1.5">
          <p>{t("dossier.wanted.associates")}</p>
          <ul className="flex flex-wrap gap-1.5">
            {wanted.associates.map((item) => (
              <li key={item.id}>
                <Link
                  href={`/people/${item.id}`}
                  className="inline-flex min-h-11 items-center rounded-full border border-border px-3 hover:border-primary hover:text-primary"
                >
                  {t("dossier.wanted.associate", { name: item.name, count: item.cases })}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </>
  );
}

function ActionsSection({ actions }: { actions: DossierAction[] }) {
  const { t } = useTranslation();
  if (!actions.length) {
    return <p>{t("dossier.actions.none")}</p>;
  }
  return (
    <>
      <ol className="flex list-decimal flex-col gap-1.5 ps-5">
        {actions.map((action) => (
          <li key={action.code}>{actionLine(action, t)}</li>
        ))}
      </ol>
      <p className="text-xs text-muted-foreground">{t("dossier.actions.note")}</p>
    </>
  );
}

function actionLine(action: DossierAction, t: Translate): string {
  switch (action.code) {
    case "trace_arrest":
      return t("dossier.actions.trace_arrest", {
        count: action.count,
        stations: action.stations.join(", "),
      });
    case "habitual":
      return t("dossier.actions.habitual", { count: action.count });
    case "bail_review":
      return t("dossier.actions.bail_review", { days: action.days });
    case "vehicle":
      return t("dossier.actions.vehicle", { plates: action.plates.join(", ") });
    case "phone_records":
      return t("dossier.actions.phone_records", { phones: action.phones.join(", ") });
    case "share_districts":
      return t("dossier.actions.share_districts", { districts: action.districts.join(", ") });
    case "alert_state":
      return t("dossier.actions.alert_state", { states: action.states.join(", ") });
    case "associates_wanted":
      return t("dossier.actions.associates_wanted", { names: action.names.join(", ") });
    case "supply_source":
      return t("dossier.actions.supply_source");
    case "review_matches":
      return t("dossier.actions.review_matches", { count: action.count });
  }
}

function CaseList({ cases }: { cases: DossierCase[] }) {
  const { t, i18n } = useTranslation();
  return (
    <ol className="flex flex-col divide-y divide-border rounded-lg border border-border">
      {cases.map((item) => (
        <li
          key={item.document_id}
          className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-1.5"
        >
          {item.case_id ? (
            <Link
              href={`/cases/${item.case_id}`}
              className="inline-flex min-h-11 items-center gap-1.5 font-medium text-primary hover:underline"
            >
              <Briefcase aria-hidden="true" className="size-3.5" />
              {t("assistant.people.crime", { number: item.fir_number ?? "—" })}
            </Link>
          ) : (
            <span className="font-medium">{item.fir_number ?? "—"}</span>
          )}
          <span className="text-muted-foreground">
            {[
              formatWhen(item.offence_on, i18n.language),
              item.nature_of_crime,
              item.station ?? item.district,
              item.litres ? t("dossier.litres", { value: item.litres }) : "",
              item.vehicles.length ? item.vehicles.join(", ") : "",
            ]
              .filter(Boolean)
              .join(" · ")}
          </span>
          {item.arrest === "to be arrested" ? (
            <Badge tone="danger">{t("dossier.wanted.badge")}</Badge>
          ) : null}
        </li>
      ))}
    </ol>
  );
}

function FollowUps({
  dossier,
  focus,
  onAsk,
}: {
  dossier: Dossier;
  focus: DossierTopic;
  onAsk: AskFollowUp;
}) {
  const { t } = useTranslation();
  const topics = SECTIONS.map((section) => section.topic).filter((topic) => topic !== focus);
  const questions = topics.map((topic) => ({
    topic,
    text: t(`dossier.ask.${topic}`, { name: dossier.name }),
  }));
  const habitual = dossier.timeline.case_count >= 3;
  return (
    <div className="flex flex-col gap-2 border-t border-border pt-3">
      <p className="text-sm font-semibold">{t("dossier.askMore")}</p>
      <ul className="flex flex-wrap gap-2">
        {questions.map((item) => (
          <li key={item.topic}>
            <button
              type="button"
              onClick={() => onAsk(item.text, { personId: dossier.person_id, focus: item.topic })}
              className="min-h-11 rounded-full border border-border bg-background px-3 py-1.5 text-left text-sm transition-colors hover:border-primary hover:bg-secondary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            >
              {item.text}
            </button>
          </li>
        ))}
        {habitual ? (
          <li>
            <button
              type="button"
              onClick={() => onAsk(t("dossier.ask.law"))}
              className="min-h-11 rounded-full border border-border bg-background px-3 py-1.5 text-left text-sm transition-colors hover:border-primary hover:bg-secondary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            >
              {t("dossier.ask.law")}
            </button>
          </li>
        ) : null}
      </ul>
    </div>
  );
}

/** The few sentences an officer should read first. */
function keyFindings(dossier: Dossier, t: Translate, language: string): string[] {
  const lines: string[] = [];
  const line = dossier.timeline;
  if (line.case_count > 1 && line.first_on && line.last_on) {
    lines.push(
      t("dossier.find.cases", {
        count: line.case_count,
        first: formatWhen(line.first_on, language),
        last: formatWhen(line.last_on, language),
      }),
    );
  } else {
    lines.push(t("dossier.find.single"));
  }
  if (line.quickest_return && line.quickest_return.days <= 90) {
    lines.push(
      t("dossier.find.quickReturn", {
        days: line.quickest_return.days,
        from: line.quickest_return.from ?? "—",
      }),
    );
  }
  if (dossier.wanted.cases.length) {
    lines.push(
      t("dossier.find.wanted", {
        count: dossier.wanted.cases.length,
        numbers: dossier.wanted.cases.map((item) => item.fir_number).join(", "),
      }),
    );
  }
  const roles = dossier.roles.map((role) => t(`dossier.role.names.${role.role}`));
  if (roles.length) {
    lines.push(t("dossier.find.roles", { roles: roles.join(", ") }));
  }
  const network = dossier.network;
  if (network.total) {
    const sellers = network.associates
      .slice(0, 3)
      .map((item) =>
        item.stations[0]
          ? t("dossier.find.associateAt", { name: item.name, place: item.stations[0].name })
          : item.name,
      )
      .join("; ");
    lines.push(
      t("dossier.find.network", { count: network.total, crews: network.crews, examples: sellers }),
    );
  }
  if (dossier.cross_border.interstate) {
    lines.push(t("dossier.find.interstate", { states: dossier.cross_border.states.join(", ") }));
  } else if (dossier.geography.gang_districts.length > 1) {
    lines.push(
      t("dossier.find.districts", { districts: dossier.geography.gang_districts.join(", ") }),
    );
  }
  if (line.volume_trend === "rising") {
    lines.push(t("dossier.find.rising", { largest: line.largest_litres ?? 0 }));
  }
  if (dossier.wanted.associates.length) {
    lines.push(t("dossier.find.associatesWanted", { count: dossier.wanted.associates.length }));
  }
  return lines;
}
