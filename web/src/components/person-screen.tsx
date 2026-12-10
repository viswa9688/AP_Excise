"use client";

import {
  Car,
  ChevronRight,
  FileText,
  GitMerge,
  History,
  MapPin,
  Phone,
  Scissors,
  Share2,
  Undo2,
  User,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { HistoryStrip } from "@/components/history-strip";
import { PeopleNav, PeopleNotices, ReasonList } from "@/components/people-shared";
import { Button } from "@/components/ui/button";
import { ApiError, getPerson, getPersonHistory, listPeople, postPeopleAction } from "@/lib/api";
import { readToken } from "@/lib/auth-storage";
import { formatWhen } from "@/lib/dates";
import type { PersonHistory } from "@/lib/graph";
import { formatPhone, formatVehicle } from "@/lib/identifiers";
import type { PeopleList, PersonAppearance, PersonDecision, PersonDetail } from "@/lib/people";

export function PersonScreen({ id }: { id: string }) {
  const { t } = useTranslation();
  const router = useRouter();
  const [person, setPerson] = useState<PersonDetail | null>(null);
  const [others, setOthers] = useState<PeopleList | null>(null);
  const [otherId, setOtherId] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    Promise.all([getPerson(token, id), listPeople(token, "")])
      .then(([detail, list]) => {
        if (cancelled) {
          return;
        }
        setPerson(detail);
        setOthers(list);
      })
      .catch(() => {
        if (!cancelled) {
          setError(t("people.failed"));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [id, t]);

  async function run(path: string, body?: Record<string, unknown>) {
    const token = readToken();
    if (!token) {
      return;
    }
    setError("");
    setMessage("");
    try {
      const result = await postPeopleAction(token, path, body);
      if (result.person_id && result.person_id !== id) {
        router.push(`/people/${result.person_id}`);
        return;
      }
      setPerson(await getPerson(token, id));
      setMessage(t("people.saved"));
    } catch (caught) {
      setError(caught instanceof ApiError ? t("people.failed") : t("people.failed"));
    }
  }

  if (!person) {
    return (
      <section>
        <h1 className="text-[1.75rem] leading-tight">{t("people.personTitle")}</h1>
        <p>{error || t("people.loading")}</p>
      </section>
    );
  }

  const names = new Set<string>();
  const phones = new Set<string>();
  const vehicles = new Set<string>();
  for (const appearance of person.appearances) {
    for (const name of appearance.facts.names ?? []) {
      names.add(name);
    }
    for (const name of appearance.facts.aliases ?? []) {
      names.add(name);
    }
    for (const phone of appearance.facts.phones ?? []) {
      phones.add(formatPhone(phone));
    }
    for (const vehicle of appearance.facts.vehicles ?? []) {
      vehicles.add(formatVehicle(vehicle));
    }
  }
  const choices = (others?.people ?? []).filter((item) => item.id !== person.id);

  const displayName = [...names].join(", ") || t("people.personTitle");
  return (
    <section className="flex flex-col gap-6">
      <header className="surface relative flex flex-col gap-5 overflow-hidden p-6 sm:flex-row sm:items-center">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-1.5 bg-[linear-gradient(90deg,var(--primary),var(--brand))]"
        />
        <span
          aria-hidden="true"
          className="flex size-16 shrink-0 items-center justify-center rounded-2xl bg-secondary text-secondary-foreground"
        >
          <User className="size-8" />
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h1 className="text-[1.75rem] leading-tight break-words">{displayName}</h1>
          <p className="flex items-center gap-1.5 text-muted-foreground">
            <MapPin aria-hidden="true" className="size-4 shrink-0" />
            {[...new Set(person.appearances.map((appearance) => appearance.district))].join(", ")}
          </p>
        </div>
        <Link
          href={`/people/${id}/network`}
          className="inline-flex min-h-11 items-center gap-2 self-start rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground shadow-[0_1px_2px_rgb(15_23_42/0.12)] transition-colors hover:bg-[color-mix(in_srgb,var(--primary),black_14%)] sm:self-center"
        >
          <Share2 aria-hidden="true" className="size-4" />
          {t("people.network")}
        </Link>
      </header>
      <PeopleNav />
      <PeopleNotices status={person.status} showMachine={hasTeluguName(person.appearances)} />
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
      <div className="grid gap-4 md:grid-cols-3">
        <FactCard icon={User} title={t("people.names")} items={[...names]} />
        <FactCard icon={Phone} title={t("people.phones")} items={[...phones]} />
        <FactCard icon={Car} title={t("people.vehicles")} items={[...vehicles]} />
      </div>
      <PersonHistory id={id} />
      <section className="flex flex-col gap-3" aria-labelledby="appearances-title">
        <h2 id="appearances-title" className="section-title">
          {t("people.cases", { count: person.appearances.length })}
        </h2>
        <ul className="grid list-none gap-4 p-0 md:grid-cols-2">
          {person.appearances.map((appearance) => (
            <li key={appearance.id} className="surface flex flex-col gap-3 p-5">
              <div className="flex items-start justify-between gap-3">
                <p className="font-semibold">{appearance.facts.names?.join(", ")}</p>
                {appearance.case_id && appearance.fir_number ? (
                  <Link href={`/cases/${appearance.case_id}`} className="underline">
                    {appearance.fir_number}
                  </Link>
                ) : null}
              </div>
              <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
                <MapPin aria-hidden="true" className="size-3.5 shrink-0" />
                <span>
                  {appearance.district}
                  {appearance.facts.father ? ` · ${appearance.facts.father}` : ""}
                  {appearance.facts.age != null ? ` · ${appearance.facts.age}` : ""}
                </span>
              </p>
              <div className="mt-auto flex flex-wrap items-center gap-2 border-t border-border pt-3">
                <Link
                  href={`/upload/${appearance.document_id}`}
                  className="group inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-primary"
                >
                  <FileText aria-hidden="true" className="size-4" />
                  <span className="group-hover:underline">{t("people.open")}</span>
                  <ChevronRight aria-hidden="true" className="size-4" />
                </Link>
                {person.appearances.length > 1 ? (
                  <Button
                    type="button"
                    variant="outline"
                    className="ms-auto h-11 min-h-11 gap-2 px-4"
                    onClick={() => run(`/people/appearances/${appearance.id}/split`)}
                  >
                    <Scissors aria-hidden="true" />
                    {t("people.split")}
                  </Button>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      </section>
      {person.hidden_case_count > 0 ? (
        <p className="text-sm text-muted-foreground">
          {t("people.hidden", {
            count: person.hidden_case_count,
            districts: person.hidden_districts.join(", "),
          })}
        </p>
      ) : null}
      {person.appearances.length > 1 ? (
        <div className="surface flex flex-col gap-4 p-5">
          <h2 className="section-title">{t("people.why")}</h2>
          {person.link_reasons.length === 0 ? <p>{t("people.noReasons")}</p> : null}
          <ul className="flex list-none flex-col gap-3 p-0">
            {person.link_reasons.map((reason) => (
              <li
                key={`${reason.left_id}-${reason.right_id}`}
                className="surface-inset flex flex-col gap-3 p-4"
              >
                <p className="w-fit rounded-full bg-secondary px-3 py-1 text-sm font-semibold text-secondary-foreground">
                  {t("people.score", { score: reason.score })}
                </p>
                <ReasonList codes={reason.reasons_for} label={t("people.for")} tone="for" />
                <ReasonList
                  codes={reason.reasons_against}
                  label={t("people.against")}
                  tone="against"
                />
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {person.can_merge && choices.length > 0 ? (
        <form
          className="surface flex flex-col gap-3 p-5 sm:flex-row sm:items-end"
          onSubmit={(event) => {
            event.preventDefault();
            if (otherId) {
              void run(`/people/${person.id}/merge`, { other_person_id: otherId });
            }
          }}
        >
          <label className="flex flex-1 flex-col gap-1.5 text-sm font-semibold">
            {t("people.mergeChoose")}
            <select
              className="field"
              value={otherId}
              onChange={(event) => setOtherId(event.target.value)}
            >
              <option value="">{t("people.mergeChoose")}</option>
              {choices.map((choice) => (
                <option key={choice.id} value={choice.id}>
                  {choice.names.join(", ") || choice.id}
                </option>
              ))}
            </select>
          </label>
          <Button type="submit" className="h-11 min-h-11 gap-2 px-4" disabled={!otherId}>
            <GitMerge aria-hidden="true" />
            {t("people.merge")}
          </Button>
        </form>
      ) : null}
      {person.decisions.length > 0 ? (
        <details className="group surface p-5">
          <summary className="flex min-h-11 w-fit cursor-pointer list-none items-center gap-2 rounded-sm section-title focus-visible:outline-2 focus-visible:outline-offset-2 [&::-webkit-details-marker]:hidden">
            <History aria-hidden="true" className="size-5 text-muted-foreground" />
            {t("people.decisionHistory")}
            <ChevronRight
              aria-hidden="true"
              className="size-4 text-muted-foreground transition-transform group-open:rotate-90"
            />
          </summary>
          <ul className="mt-4 flex list-none flex-col gap-0 border-s-2 border-border p-0 ps-5">
            {person.decisions.map((decision) => (
              <li key={decision.id} className="relative pb-4 last:pb-0">
                <span
                  aria-hidden="true"
                  className="absolute -start-[1.6875rem] top-1.5 size-3 rounded-full border-2 border-card bg-primary"
                />
                <DecisionText decision={decision} />
                {decision.can_undo ? (
                  <Button
                    type="button"
                    variant="outline"
                    className="mt-2 h-11 min-h-11 gap-2 px-4"
                    onClick={() => run(`/people/decisions/${decision.id}/undo`)}
                  >
                    <Undo2 aria-hidden="true" />
                    {t("people.undo")}
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </section>
  );
}

function FactCard({
  icon: Icon,
  title,
  items,
}: {
  icon: LucideIcon;
  title: string;
  items: string[];
}) {
  return (
    <section className="surface flex flex-col gap-3 p-5">
      <h2 className="flex items-center gap-2.5 text-sm font-semibold text-muted-foreground">
        <span className="icon-tile size-8 bg-secondary text-secondary-foreground">
          <Icon aria-hidden="true" className="size-4" />
        </span>
        {title}
      </h2>
      {items.length === 0 ? (
        <p className="text-sm text-muted-foreground">—</p>
      ) : (
        <ul className="flex list-none flex-wrap gap-1.5 p-0">
          {items.map((item) => (
            <li
              key={item}
              className="rounded-lg border border-border bg-surface-raised px-2.5 py-1 font-medium"
            >
              {item}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function DecisionText({ decision }: { decision: PersonDecision }) {
  const { t, i18n } = useTranslation();
  const language = i18n.language.startsWith("te") ? "te" : "en";
  const kind = t(`people.decisionKinds.${decision.kind}`, { defaultValue: decision.kind });
  const left = sideLabel(decision.left, t);
  const right = decision.right ? sideLabel(decision.right, t) : "";
  const when = formatWhen(decision.created_at, language);
  return (
    <p>
      {right
        ? t("people.decisionBetween", { decision: kind, left, right })
        : t("people.decisionOne", { decision: kind, left })}{" "}
      {t("people.decisionMeta", { when, actor: decision.actor_name })}
    </p>
  );
}

function sideLabel(side: PersonDecision["left"], t: (key: string) => string): string {
  if (!side || side.hidden) {
    return t("people.otherDistrict");
  }
  return side.name || t("people.otherDistrict");
}

function hasTeluguName(appearances: PersonAppearance[]): boolean {
  const text = appearances
    .flatMap((appearance) => [
      ...(appearance.facts.names ?? []),
      ...(appearance.facts.aliases ?? []),
      appearance.facts.father ?? "",
    ])
    .join(" ");
  return /[\u0C00-\u0C7F]/.test(text);
}

function PersonHistory({ id }: { id: string }) {
  const [history, setHistory] = useState<PersonHistory | null>(null);
  useEffect(() => {
    const token = readToken();
    if (!token) {
      return;
    }
    let cancelled = false;
    getPersonHistory(token, id)
      .then((next) => {
        if (!cancelled) {
          setHistory(next);
        }
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [id]);
  if (!history) {
    return null;
  }
  return <HistoryStrip history={history} />;
}
