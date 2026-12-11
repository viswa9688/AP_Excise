"use client";

import {
  AlertTriangle,
  Briefcase,
  ClipboardList,
  Copy,
  Globe2,
  Link2,
  ListChecks,
  MapPin,
  Package,
  ScanSearch,
  Search,
  Users,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useTranslation } from "react-i18next";

import { Section, type AskFollowUp } from "@/components/assistant-dossier";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type {
  BriefAccused,
  BriefCase,
  BriefInquiry,
  BriefSignal,
  BriefTodo,
  CaseBrief,
  CaseMatches,
  CaseTopic,
} from "@/lib/case-brief";
import { formatWhen } from "@/lib/dates";

type Translate = ReturnType<typeof useTranslation>["t"];

const PRIORITY_TONE: Record<CaseBrief["priority"]["level"], BadgeTone> = {
  high: "danger",
  medium: "warning",
  low: "neutral",
};

const SECTIONS: Array<{ topic: Exclude<CaseTopic, "summary">; icon: LucideIcon }> = [
  { topic: "accused", icon: Users },
  { topic: "links", icon: Link2 },
  { topic: "location", icon: MapPin },
  { topic: "seizure", icon: Package },
  { topic: "similar", icon: Copy },
  { topic: "cross_border", icon: Globe2 },
  { topic: "todo", icon: ClipboardList },
  { topic: "inquiry", icon: ListChecks },
];

export function CaseBriefAnswer({
  brief,
  focus,
  onAsk,
}: {
  brief: CaseBrief;
  focus: CaseTopic;
  onAsk: AskFollowUp;
}) {
  const { t, i18n } = useTranslation();
  const ordered =
    focus === "summary"
      ? SECTIONS
      : [
          ...SECTIONS.filter((section) => section.topic === focus),
          ...SECTIONS.filter((section) => section.topic !== focus),
        ];
  const facts = [
    formatWhen(brief.offence_on, i18n.language),
    brief.nature_of_crime,
    [brief.station, brief.district].filter(Boolean).join(", "),
    t(`cases.statuses.${brief.status}`, { defaultValue: brief.status }),
  ].filter(Boolean);
  return (
    <article className="flex w-full max-w-[95%] flex-col gap-4 rounded-2xl rounded-bl-sm border border-border bg-card p-4">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <span className="icon-tile size-10 shrink-0 rounded-full bg-secondary text-secondary-foreground">
            <Briefcase aria-hidden="true" className="size-5" />
          </span>
          <div className="flex min-w-0 flex-col gap-0.5">
            <p className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
              {t("brief.kicker")}
            </p>
            <h3 className="text-lg font-semibold">
              {t("assistant.people.crime", { number: brief.fir_number })}
            </h3>
            <p className="text-sm text-muted-foreground">{facts.join(" · ")}</p>
            {brief.place ? (
              <p className="text-sm text-muted-foreground">
                {t("brief.place", { place: brief.place })}
              </p>
            ) : null}
            {brief.title ? <p className="text-sm text-muted-foreground">{brief.title}</p> : null}
            {brief.sections.length ? (
              <p className="text-sm text-muted-foreground">
                {t("brief.sections", {
                  sections: brief.sections
                    .map((row) => [row.section, row.act].filter(Boolean).join(", "))
                    .join("; "),
                })}
              </p>
            ) : null}
          </div>
        </div>
        <div className="flex flex-col items-end gap-1.5">
          <Badge tone={PRIORITY_TONE[brief.priority.level]}>
            {t(`brief.priority.${brief.priority.level}`)}
          </Badge>
          <span className="text-xs text-muted-foreground">
            {brief.priority.reasons.map((reason) => t(`brief.reasons.${reason}`)).join(" · ")}
          </span>
        </div>
      </header>

      <section aria-label={t("dossier.findings")} className="flex flex-col gap-2">
        <h4 className="text-sm font-semibold">{t("dossier.findings")}</h4>
        <ul className="flex flex-col gap-1.5">
          {keyFindings(brief, t).map((line) => (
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
            key={`${brief.case_id}-${focus}-${topic}`}
            topic={`case-${topic}`}
            icon={icon}
            open={topic === focus}
            title={t(`brief.topics.${topic}`)}
          >
            {topic === "accused" ? <AccusedSection brief={brief} onAsk={onAsk} /> : null}
            {topic === "links" ? <LinksSection brief={brief} /> : null}
            {topic === "location" ? <LocationSection brief={brief} /> : null}
            {topic === "seizure" ? <SeizureSection brief={brief} /> : null}
            {topic === "similar" ? <SimilarSection brief={brief} /> : null}
            {topic === "cross_border" ? <BorderSection brief={brief} /> : null}
            {topic === "todo" ? <TodoSection brief={brief} /> : null}
            {topic === "inquiry" ? <InquirySection brief={brief} /> : null}
          </Section>
        ))}
      </div>

      <div className="flex flex-wrap gap-2">
        <Button asChild variant="secondary">
          <Link href={`/cases/${brief.case_id}`}>
            <Briefcase aria-hidden="true" className="size-4" />
            {t("brief.openCase")}
          </Link>
        </Button>
        {brief.map_people.length ? (
          <Button asChild variant="secondary">
            <Link href={`/map?people=${brief.map_people.join(",")}`}>
              <MapPin aria-hidden="true" className="size-4" />
              {t("brief.mapAccused")}
            </Link>
          </Button>
        ) : null}
      </div>

      <div className="flex flex-col gap-2 border-t border-border pt-3">
        <p className="text-sm font-semibold">{t("dossier.askMore")}</p>
        <ul className="flex flex-wrap gap-2">
          {SECTIONS.filter((section) => section.topic !== focus).map(({ topic }) => {
            const text = t(`brief.ask.${topic}`, { number: brief.fir_number });
            return (
              <li key={topic}>
                <button
                  type="button"
                  onClick={() => onAsk(text, { caseId: brief.case_id, focus: topic })}
                  className="min-h-11 rounded-full border border-border bg-background px-3 py-1.5 text-left text-sm transition-colors hover:border-primary hover:bg-secondary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                >
                  {text}
                </button>
              </li>
            );
          })}
        </ul>
      </div>

      <p className="text-xs text-muted-foreground">{t("brief.privacy")}</p>
    </article>
  );
}

function AccusedSection({ brief, onAsk }: { brief: CaseBrief; onAsk: AskFollowUp }) {
  const { t } = useTranslation();
  if (!brief.accused.length) {
    return <p>{t("brief.accused.none")}</p>;
  }
  return (
    <ul className="flex flex-col gap-2">
      {brief.accused.map((item) => (
        <AccusedRow key={item.person_id} item={item} onAsk={onAsk} />
      ))}
    </ul>
  );
}

function AccusedRow({ item, onAsk }: { item: BriefAccused; onAsk: AskFollowUp }) {
  const { t, i18n } = useTranslation();
  const details = [
    item.father ? t("assistant.people.father", { name: item.father }) : "",
    item.age ? t("assistant.people.age", { age: item.age }) : "",
    item.occupation ?? "",
  ].filter(Boolean);
  return (
    <li className="flex flex-col gap-1.5 rounded-lg border border-border p-2.5">
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded bg-secondary px-1.5 py-0.5 text-xs font-semibold text-secondary-foreground">
          {item.label}
        </span>
        <Link
          href={`/people/${item.person_id}`}
          className="inline-flex min-h-11 items-center font-semibold text-primary hover:underline"
        >
          {item.name || t("assistant.people.unnamed")}
        </Link>
        {item.arrest === "to be arrested" ? (
          <Badge tone="danger">{t("dossier.wanted.badge")}</Badge>
        ) : item.arrest === "arrested" ? (
          <Badge tone="success">{t("brief.accused.arrested")}</Badge>
        ) : null}
        {item.home_states.length ? (
          <Badge tone="warning">{item.home_states.join(", ")}</Badge>
        ) : null}
      </div>
      {details.length ? <p className="text-muted-foreground">{details.join(" · ")}</p> : null}
      {item.address ? <p className="text-muted-foreground">{item.address}</p> : null}
      <p>
        {item.case_count > 1
          ? t("brief.accused.history", {
              count: item.case_count,
              first: formatWhen(item.first_on, i18n.language),
            })
          : t("brief.accused.first")}
        {item.days_since_last != null
          ? ` ${t("brief.accused.gap", { days: item.days_since_last })}`
          : ""}
        {item.wanted_elsewhere
          ? ` ${t("brief.accused.wantedElsewhere", { count: item.wanted_elsewhere })}`
          : ""}
      </p>
      {item.other_cases.length ? <CaseList cases={item.other_cases} /> : null}
      {item.hidden_cases ? (
        <p className="text-xs text-muted-foreground">
          {t("assistant.people.hidden", { count: item.hidden_cases })}
        </p>
      ) : null}
      <Button
        type="button"
        variant="secondary"
        className="w-fit"
        onClick={() =>
          onAsk(`${t("assistant.people.analyse")} ${item.name}`, {
            personId: item.person_id,
            focus: "summary",
          })
        }
      >
        <ScanSearch aria-hidden="true" className="size-4" />
        {t("brief.accused.analyse", { name: item.name })}
      </Button>
    </li>
  );
}

function LinksSection({ brief }: { brief: CaseBrief }) {
  const { t } = useTranslation();
  const links = brief.links;
  if (!links.case_total && !links.wider_total) {
    return <p>{t("brief.links.none")}</p>;
  }
  return (
    <>
      {links.phones.map((phone) => (
        <p key={phone.phone} className="flex items-start gap-2">
          <AlertTriangle
            aria-hidden="true"
            className="mt-0.5 size-4 shrink-0 text-warning-border"
          />
          {t("brief.links.phone", {
            name: phone.accused,
            phone: phone.phone,
            people: phone.people.map((person) => person.name).join(", ") || "—",
            cases: phone.cases.map((item) => item.fir_number).join(", "),
          })}
        </p>
      ))}
      {links.vehicles.map((vehicle) => (
        <p key={vehicle.plate} className="flex items-start gap-2">
          <AlertTriangle
            aria-hidden="true"
            className="mt-0.5 size-4 shrink-0 text-warning-border"
          />
          {t("brief.links.vehicle", {
            plate: vehicle.plate,
            cases: vehicle.cases.map((item) => item.fir_number).join(", "),
          })}
        </p>
      ))}
      {links.case_total ? (
        <>
          <p>{t("brief.links.cases", { count: links.case_total })}</p>
          <CaseList cases={links.cases} showVia />
        </>
      ) : null}
      {links.wider.length ? (
        <div className="flex flex-col gap-1.5">
          <p>{t("brief.links.wider", { count: links.wider_total })}</p>
          <ul className="flex flex-col gap-1">
            {links.wider.map((person) => (
              <li key={person.id}>
                <Link
                  href={`/people/${person.id}`}
                  className="inline-flex min-h-11 items-center font-medium text-primary hover:underline"
                >
                  {person.name || t("assistant.people.unnamed")}
                </Link>{" "}
                <span className="text-muted-foreground">
                  {t("brief.links.widerLine", {
                    via: person.via.join(", "),
                    shared: person.shared_cases,
                    count: person.case_count,
                    stations: person.stations.join(", ") || "—",
                  })}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </>
  );
}

function LocationSection({ brief }: { brief: CaseBrief }) {
  const { t } = useTranslation();
  const place = brief.location;
  if (!place.placed) {
    return (
      <>
        <p>{t("brief.location.unplaced")}</p>
        <p>{t("brief.location.station", { count: place.station_last_year })}</p>
      </>
    );
  }
  return (
    <>
      <p>
        {t("brief.location.near", { count: place.near_total, km: place.radius_km })}{" "}
        {t("brief.location.recent", {
          recent: place.near_recent,
          previous: place.near_previous,
        })}{" "}
        {t(`brief.location.trend.${place.trend}`)}
      </p>
      {place.kinds.length ? (
        <p>
          {t("brief.location.kinds", {
            kinds: place.kinds
              .map((entry) => `${t(`map.kinds.${entry.kind}`)} (${entry.count})`)
              .join(", "),
          })}
        </p>
      ) : null}
      {place.repeat_people.length ? (
        <p>
          {t("brief.location.repeaters", {
            people: place.repeat_people
              .map((person) => `${person.name} (${person.count})`)
              .join(", "),
          })}
        </p>
      ) : null}
      <p>{t("brief.location.station", { count: place.station_last_year })}</p>
      {place.near.length ? <CaseList cases={place.near} /> : null}
    </>
  );
}

function SeizureSection({ brief }: { brief: CaseBrief }) {
  const { t } = useTranslation();
  const seizure = brief.seizure;
  return (
    <>
      {seizure.items.length ? (
        <ul className="flex list-disc flex-col gap-1 ps-5">
          {seizure.items.map((row, index) => (
            <li key={index}>{[row.item, row.quantity, row.unit].filter(Boolean).join(" ")}</li>
          ))}
        </ul>
      ) : (
        <p>{t("brief.seizure.none")}</p>
      )}
      {seizure.larger_than_pct != null && seizure.station_median != null ? (
        <p>
          {t("brief.seizure.compare", {
            pct: seizure.larger_than_pct,
            median: seizure.station_median,
            largest: seizure.station_largest ?? 0,
            count: seizure.station_cases,
          })}
        </p>
      ) : null}
      {seizure.non_duty_paid ? <p>{t("brief.seizure.ndpl")}</p> : null}
      {seizure.vehicles.length ? (
        <p>
          {t("brief.seizure.vehicles", {
            plates: seizure.vehicles
              .map((vehicle) =>
                vehicle.state ? `${vehicle.plate} (${vehicle.state})` : vehicle.plate,
              )
              .join(", "),
          })}
        </p>
      ) : null}
    </>
  );
}

function SimilarSection({ brief }: { brief: CaseBrief }) {
  const { t } = useTranslation();
  if (!brief.similar.length) {
    return <p>{t("brief.similar.none")}</p>;
  }
  return (
    <>
      <p>{t("brief.similar.intro")}</p>
      <CaseList cases={brief.similar} />
    </>
  );
}

function BorderSection({ brief }: { brief: CaseBrief }) {
  const { t } = useTranslation();
  const signals = brief.cross_border.signals;
  if (!signals.length) {
    return <p>{t("brief.border.none")}</p>;
  }
  return (
    <>
      {brief.cross_border.interstate ? (
        <p>{t("dossier.border.interstate", { states: brief.cross_border.states.join(", ") })}</p>
      ) : null}
      <ul className="flex list-disc flex-col gap-1 ps-5">
        {signals.map((signal, index) => (
          <li key={index}>{signalLine(signal, t)}</li>
        ))}
      </ul>
    </>
  );
}

function signalLine(signal: BriefSignal, t: Translate): string {
  switch (signal.type) {
    case "home_state":
      return t("dossier.border.home", { state: signal.state, who: signal.who });
    case "non_duty_paid":
      return t("dossier.border.ndpl", { number: signal.fir_number });
    case "vehicle_state":
      return t("dossier.border.vehicle", { state: signal.state, plate: signal.plate });
    case "linked_districts":
      return t("brief.border.districts", { districts: signal.districts.join(", ") });
  }
}

function TodoSection({ brief }: { brief: CaseBrief }) {
  const { t, i18n } = useTranslation();
  if (!brief.todo.length) {
    return <p>{t("brief.todo.none")}</p>;
  }
  return (
    <ul className="flex flex-col gap-1.5">
      {brief.todo.map((item) => (
        <li key={item.code} className="flex gap-2">
          <span
            aria-hidden="true"
            className="mt-1 size-3.5 shrink-0 rounded-sm border border-border"
          />
          <span>{todoLine(item, t, i18n.language)}</span>
        </li>
      ))}
    </ul>
  );
}

function todoLine(item: BriefTodo, t: Translate, language: string): string {
  switch (item.code) {
    case "arrest_pending":
      return t("brief.todo.arrest_pending", { names: item.names.join(", ") });
    case "review_documents":
      return t("brief.todo.review_documents", { count: item.count });
    case "missing":
      return t("brief.todo.missing", {
        fields: item.fields.map((field) => t(`brief.todo.fields.${field}`)).join(", "),
      });
    case "chargesheet_due":
      return item.days_left < 0
        ? t("brief.todo.chargesheet_overdue", {
            due: formatWhen(item.due, language),
            days: -item.days_left,
          })
        : t("brief.todo.chargesheet_due", {
            due: formatWhen(item.due, language),
            days: item.days_left,
          });
    default:
      return t(`brief.todo.${item.code}`);
  }
}

function InquirySection({ brief }: { brief: CaseBrief }) {
  const { t } = useTranslation();
  if (!brief.inquiry.length) {
    return <p>{t("brief.inquiry.none")}</p>;
  }
  return (
    <>
      <ol className="flex list-decimal flex-col gap-1.5 ps-5">
        {brief.inquiry.map((item, index) => (
          <li key={`${item.code}-${index}`}>{inquiryLine(item, t)}</li>
        ))}
      </ol>
      <p className="text-xs text-muted-foreground">{t("dossier.actions.note")}</p>
    </>
  );
}

function inquiryLine(item: BriefInquiry, t: Translate): string {
  switch (item.code) {
    case "trace":
      return item.partners.length
        ? t("brief.inquiry.trace_partners", {
            name: item.name,
            partners: item.partners.join(", "),
          })
        : t("brief.inquiry.trace", { name: item.name });
    case "habitual":
      return t("brief.inquiry.habitual", { name: item.name, count: item.count });
    case "repeat":
      return t("brief.inquiry.repeat", { name: item.name });
    case "bail":
      return t("brief.inquiry.bail", { name: item.name, days: item.days });
    case "phone":
      return t("brief.inquiry.phone", {
        name: item.name,
        phone: item.phone,
        people: item.people.join(", ") || "—",
        cases: item.cases.join(", "),
      });
    case "vehicle":
      return t("brief.inquiry.vehicle", { plate: item.plate, cases: item.cases.join(", ") });
    case "vehicle_owner":
      return t("brief.inquiry.vehicle_owner", { plate: item.plate });
    case "source":
      return item.makers.length
        ? t("brief.inquiry.source_makers", { cases: item.makers.join(", ") })
        : t("brief.inquiry.source");
    case "hotspot":
      return t("brief.inquiry.hotspot", { count: item.count });
    case "similar":
      return t("brief.inquiry.similar", { cases: item.cases.join(", ") });
    case "interstate":
      return t("brief.inquiry.interstate", { states: item.states.join(", ") });
    case "districts":
      return t("brief.inquiry.districts", { districts: item.districts.join(", ") });
  }
}

function CaseList({ cases, showVia = false }: { cases: BriefCase[]; showVia?: boolean }) {
  const { t, i18n } = useTranslation();
  return (
    <ol className="flex flex-col divide-y divide-border rounded-lg border border-border">
      {cases.map((item) => (
        <li key={item.case_id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-1.5">
          <Link
            href={`/cases/${item.case_id}`}
            className="inline-flex min-h-11 items-center gap-1.5 font-medium text-primary hover:underline"
          >
            <Briefcase aria-hidden="true" className="size-3.5" />
            {t("assistant.people.crime", { number: item.fir_number })}
          </Link>
          <span className="text-muted-foreground">
            {[
              formatWhen(item.offence_on, i18n.language),
              item.nature_of_crime,
              item.station ?? item.district,
              item.litres ? t("dossier.litres", { value: item.litres }) : "",
              item.distance_km != null ? t("brief.km", { km: item.distance_km }) : "",
              showVia && item.via?.length ? t("brief.links.via", { via: item.via.join(", ") }) : "",
            ]
              .filter(Boolean)
              .join(" · ")}
          </span>
        </li>
      ))}
    </ol>
  );
}

export function CaseMatchesAnswer({ result, onAsk }: { result: CaseMatches; onAsk: AskFollowUp }) {
  const { t, i18n } = useTranslation();
  return (
    <article className="flex max-w-[95%] flex-col gap-3 rounded-2xl rounded-bl-sm border border-border bg-card p-4">
      <p className="flex items-start gap-2 font-semibold">
        <Search aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-primary" />
        {t("brief.matches", { count: result.cases.length, number: result.number })}
      </p>
      <ul className="flex flex-col gap-2">
        {result.cases.map((item) => (
          <li
            key={item.case_id}
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border p-2.5"
          >
            <span className="flex flex-col">
              <span className="font-medium">
                {t("assistant.people.crime", { number: item.fir_number })}
              </span>
              <span className="text-sm text-muted-foreground">
                {[
                  formatWhen(item.offence_on, i18n.language),
                  item.nature_of_crime,
                  [item.station, item.district].filter(Boolean).join(", "),
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
            </span>
            <Button
              type="button"
              onClick={() =>
                onAsk(t("brief.analyseCase", { number: item.fir_number }), {
                  caseId: item.case_id,
                  focus: "summary",
                })
              }
            >
              <ScanSearch aria-hidden="true" className="size-4" />
              {t("assistant.people.analyse")}
            </Button>
          </li>
        ))}
      </ul>
    </article>
  );
}

/** The few sentences an officer should read first. */
function keyFindings(brief: CaseBrief, t: Translate): string[] {
  const lines: string[] = [];
  const repeaters = brief.accused.filter((item) => item.case_count > 1);
  if (brief.accused.length) {
    lines.push(
      repeaters.length
        ? t("brief.find.repeaters", {
            count: brief.accused.length,
            repeat: repeaters.length,
            names: repeaters.map((item) => `${item.name} (${item.case_count})`).join(", "),
          })
        : t("brief.find.firstTimers", { count: brief.accused.length }),
    );
  }
  const atLarge = brief.accused.filter((item) => item.arrest === "to be arrested");
  if (atLarge.length) {
    lines.push(
      t("brief.find.atLarge", {
        count: atLarge.length,
        names: atLarge.map((item) => item.name).join(", "),
      }),
    );
  }
  if (brief.links.phones.length || brief.links.vehicles.length) {
    lines.push(
      t("brief.find.hidden", {
        phones: brief.links.phones.length,
        vehicles: brief.links.vehicles.length,
      }),
    );
  }
  if (brief.links.case_total) {
    lines.push(t("brief.find.linked", { count: brief.links.case_total }));
  }
  if (brief.location.placed && brief.location.trend === "growing") {
    lines.push(
      t("brief.find.hotspot", {
        recent: brief.location.near_recent,
        previous: brief.location.near_previous,
        km: brief.location.radius_km,
      }),
    );
  }
  if ((brief.seizure.larger_than_pct ?? 0) >= 75) {
    lines.push(t("brief.find.bigSeizure", { pct: brief.seizure.larger_than_pct }));
  }
  if (brief.cross_border.interstate) {
    lines.push(t("dossier.find.interstate", { states: brief.cross_border.states.join(", ") }));
  }
  const due = brief.todo.find((item) => item.code === "chargesheet_due");
  if (due && due.code === "chargesheet_due" && due.days_left < 15) {
    lines.push(
      due.days_left < 0
        ? t("brief.find.overdue", { days: -due.days_left })
        : t("brief.find.due", { days: due.days_left }),
    );
  }
  return lines;
}
